"""Standard-library HTTP/1.1 transport."""
import asyncio
from copy import copy
from email.message import Message
import http.client
from http.cookiejar import CookieJar, DefaultCookiePolicy, eff_request_host
import socket
import ssl
from threading import RLock
from time import monotonic
from types import SimpleNamespace
from urllib.parse import urljoin, urlsplit, urlunsplit
from urllib.request import Request

from .cookies import cookie_to_core_dict, core_cookie_to_stdlib

from .profiles import DEFAULT_IMPERSONATE
from .exceptions import (
    ChunkedEncodingError, ConnectTimeout, ConnectionError, InvalidURL, ProxyError,
    ReadTimeout, SSLError, TooManyRedirects,
)

_REDIRECT_CODES = {301, 302, 303, 307, 308}
_ENTITY_HEADERS = {'content-length', 'content-type', 'transfer-encoding'}
_ORIGIN_HEADERS = {'authorization', 'cookie', 'host', 'proxy-authorization'}


def _cookie_jar():
    return CookieJar(DefaultCookiePolicy(strict_ns_domain=DefaultCookiePolicy.DomainStrictNonDomain))


def _transport_cookie(row):
    cookie = core_cookie_to_stdlib(row)
    # Rows have no host-only flag; require an explicit leading dot for subdomains.
    cookie.domain_specified = cookie.domain.startswith('.')
    return cookie


def _origin(url):
    parsed = urlsplit(url)
    default_port = 443 if parsed.scheme == 'https' else 80
    return parsed.scheme, parsed.hostname, parsed.port if parsed.port is not None else default_port


def _redirect_options(options, status, target):
    result = dict(options, url=target)
    method = options['method']
    if (status in {302, 303} and method != 'HEAD') or (status == 301 and method == 'POST'):
        result['method'] = 'GET'
    excluded = set()
    if status not in {307, 308}:
        excluded.update(_ENTITY_HEADERS)
        result['body'] = None
    if _origin(options['url']) != _origin(target):
        excluded.update(_ORIGIN_HEADERS)
        result['cert'] = None
    result['headers'] = [(key, value) for key, value in (options['headers'] or ())
                         if key.lower() not in excluded]
    return result


def _tls_info(sock):
    if sock is None:
        return None
    suite = sock.cipher()
    cert = sock.getpeercert() or {}
    subject = ', '.join(f'{key}={value}' for group in cert.get('subject', ()) for key, value in group)
    return SimpleNamespace(version=sock.version(), cipher=suite[0] if suite else None,
                           resumed=sock.session_reused, alpn=sock.selected_alpn_protocol(),
                           peer_cert_subject=subject or None)


class _Body:
    def __init__(self, response, release):
        self._response, self._release = response, release

    def next_chunk(self):
        try:
            chunk = self._response.read1(65536)
            remaining = self._response.length
            if not chunk and isinstance(remaining, int) and remaining > 0:
                raise http.client.IncompleteRead(b'', remaining)
            return chunk or None
        except http.client.IncompleteRead as error:
            raise ChunkedEncodingError('HTTP response body ended prematurely') from error
        except (TimeoutError, socket.timeout) as error:
            raise ReadTimeout(str(error)) from error
        except (OSError, http.client.HTTPException) as error:
            raise ConnectionError(str(error)) from error

    async def anext_chunk(self):
        return await asyncio.to_thread(self.next_chunk)

    def close(self):
        try:
            self._response.close()
        finally:
            self._release()


class Http1Transport:
    """HTTP/1.1 transport with explicit routing and no direct fallback."""

    def __init__(self):
        self._lock = RLock()
        self._active = set()
        self._closed = False
        self._cookies = _cookie_jar()
        self._unscoped = {}

    def clear_cookies(self):
        with self._lock:
            self._cookies.clear()
            self._unscoped.clear()

    def set_cookies(self, rows):
        with self._lock:
            for row in rows:
                cookie = _transport_cookie(row)
                if cookie.domain:
                    self._cookies.set_cookie(cookie)
                else:
                    self._unscoped[cookie.name, cookie.path] = cookie

    def _cookie_header(self, url, initial_origin, request_jar, headers):
        outbound = Request(url)
        if any(key.lower() == 'cookie' for key, _ in headers or ()):
            return None
        overlay = _cookie_jar()
        same_origin = initial_origin == _origin(url)

        def add(cookie):
            if cookie.domain:
                overlay.set_cookie(cookie)
            elif same_origin:
                bound = copy(cookie)
                bound.domain = eff_request_host(outbound)[1]
                bound.domain_specified = False
                overlay.set_cookie(bound)

        with self._lock:
            for cookie in self._cookies:
                overlay.set_cookie(cookie)
            for cookie in self._unscoped.values():
                add(cookie)
        for cookie in request_jar:
            add(cookie)
        # Blank-domain configured cookies are limited to the starting origin of this call.
        # CookieJar's default path and scheme checks still apply.
        overlay.add_cookie_header(outbound)
        return outbound.get_header('Cookie')

    def _extract_cookies(self, url, headers):
        message = Message()
        for name, value in headers:
            if name.lower() in {'set-cookie', 'set-cookie2'}:
                message[name] = value
        if not message:
            return [], ()
        source = Request(url)
        with self._lock:
            before = {(c.domain, c.path, c.name): c for c in self._cookies}
            self._cookies.extract_cookies(SimpleNamespace(info=lambda: message), source)
            after = {(c.domain, c.path, c.name): c for c in self._cookies}
            accepted = [cookie_to_core_dict(c) for key, c in after.items() if before.get(key) is not c]
            removed = tuple(key for key in before if key not in after)
            return accepted, removed

    def _release(self, conn):
        with self._lock:
            self._active.discard(conn)
        conn.close()

    def close(self):
        with self._lock:
            self._closed = True
            active, self._active = self._active, set()
        for conn in active:
            conn.close()

    def request_sync(self, *, allow_redirects=True, max_redirects=30, **options):
        history = []
        start = _origin(options['url'])
        scoped = _cookie_jar()
        for row in options.get('cookies') or ():
            scoped.set_cookie(_transport_cookie(row))
        while True:
            headers = options.get('headers')
            cookie_header = self._cookie_header(options['url'], start, scoped, headers)
            actual = dict(options, headers=[*(headers or ()), ('Cookie', cookie_header)]) if cookie_header else options
            reply = self._request_once(**actual)
            reply.cookies, reply.cookie_removals = self._extract_cookies(reply.url, reply.headers)
            location = next((value for key, value in reply.headers if key.lower() == 'location'), '')
            if not allow_redirects or reply.status_code not in _REDIRECT_CODES or not location:
                reply.history = history
                return reply
            stream = getattr(reply, 'stream', None)
            if stream is not None:
                stream.close()
                reply.stream = None
            if len(history) >= max_redirects:
                raise TooManyRedirects(f'Exceeded {max_redirects} redirects')
            target = urljoin(options['url'], location)
            try:
                destination = _origin(target)
            except ValueError as error:
                raise InvalidURL('Invalid redirect URL') from error
            if destination[0] not in {'http', 'https'} or not destination[1]:
                raise InvalidURL('Redirect target must be an HTTP origin')
            history.append(reply)
            options = _redirect_options(options, reply.status_code, target)

    def _request_once(self, *, method, url, headers, body, cookies, proxies, connect_timeout_ms,
                      read_timeout_ms, verify, ca_bundle_path, cert, stream, http_version, **options):
        if options.get('profile_overrides') or options.get('impersonate', DEFAULT_IMPERSONATE) != DEFAULT_IMPERSONATE:
            raise NotImplementedError('Custom profiles require a transport adapter with profile support')
        parsed = urlsplit(url)
        proxy = None
        if proxies and any(k != 'no' and v for k, v in proxies.items()):
            address = proxies.get(parsed.scheme) or proxies.get('all')
            if parsed.scheme not in {'http', 'https'} or not address:
                raise ProxyError('This route requires an HTTP proxy adapter')
            try:
                proxy = urlsplit(address)
                valid = (proxy.scheme == 'http' and proxy.hostname and proxy.path in {'', '/'}
                         and proxy.username is None and not proxy.query and not proxy.fragment
                         and (proxy.port is None or proxy.port > 0))
            except ValueError:
                valid = False
            if not valid:
                raise ProxyError('Expected an unauthenticated http:// proxy origin')
        proxy_auth = next((v for k, v in (headers or ())
                           if k.lower() == 'proxy-authorization'), None) if proxy else None
        if proxy_auth is not None and any(not ' ' <= char <= '~' for char in proxy_auth):
            raise ProxyError('Invalid proxy authorization header')
        if http_version not in {'auto', 'h1'}:
            raise NotImplementedError('The default transport implements HTTP/1.1')
        if cert is not None and parsed.scheme != 'https':
            raise InvalidURL('Client certificates require an HTTPS origin')
        if parsed.scheme not in {'http', 'https'} or not parsed.hostname:
            raise InvalidURL('A valid HTTP origin is required')
        opts = {'port': parsed.port, 'timeout': None if connect_timeout_ms is None else connect_timeout_ms / 1000}
        if parsed.scheme == 'https':
            try:
                context = ssl.create_default_context(cafile=ca_bundle_path)
            except (OSError, ValueError) as error:
                raise SSLError('Could not load the configured CA trust store') from error
            if not verify:
                context.check_hostname = False
                context.verify_mode = ssl.CERT_NONE
            if cert is not None:
                if isinstance(cert, tuple) and len(cert) != 2:
                    raise ValueError('cert must be a PEM path or a pair of PEM paths')
                certfile, keyfile = cert if isinstance(cert, tuple) else (cert, None)
                try:
                    context.load_cert_chain(certfile, keyfile, password=lambda: '')
                except (OSError, ValueError) as error:
                    raise SSLError('Could not load the configured client certificate') from error
            context.set_alpn_protocols(['http/1.1'])
            if proxy is None:
                conn = http.client.HTTPSConnection(parsed.hostname, context=context, **opts)
            else:
                conn = http.client.HTTPSConnection(proxy.hostname, port=proxy.port or 80,
                                                   timeout=opts['timeout'], context=context)
                if proxy_auth is not None:
                    conn.set_tunnel(parsed.hostname, port=parsed.port or 443,
                                    headers={'Proxy-Authorization': proxy_auth})
                else:
                    conn.set_tunnel(parsed.hostname, port=parsed.port or 443)
        else:
            peer = proxy if proxy is not None else parsed
            conn = http.client.HTTPConnection(peer.hostname, **dict(opts, port=peer.port))
        with self._lock:
            if self._closed:
                raise RuntimeError('Transport is closed')
            self._active.add(conn)
        transferred = False
        connected = False
        started = monotonic()
        try:
            conn.connect()
            connected = True
            with self._lock:
                if self._closed:
                    raise RuntimeError('Transport is closed')
            if conn.sock is not None:
                conn.sock.settimeout(None if read_timeout_ms is None else read_timeout_ms / 1000)
            tls_info = _tls_info(conn.sock) if parsed.scheme == 'https' else None
            authority = parsed.netloc.rsplit('@', 1)[-1]
            path = urlunsplit(('http', authority, parsed.path or '/', parsed.query, '')) if proxy and parsed.scheme == 'http' else urlunsplit(('', '', parsed.path or '/', parsed.query, ''))
            forward_proxy = proxy is not None and parsed.scheme == 'http'
            outbound = {k: v for k, v in (headers or ())
                        if v is not None and (forward_proxy or k.lower() != 'proxy-authorization')}
            conn.request(method, path, body=body, headers=outbound)
            reply = conn.getresponse()
            result = SimpleNamespace(status_code=reply.status, reason=reply.reason, url=url,
                                     http_version={10: 'HTTP/1.0', 11: 'HTTP/1.1'}.get(reply.version, 'HTTP/1.1'),
                                     headers=reply.getheaders(), elapsed_ms=(monotonic() - started) * 1000,
                                     tls_info=tls_info)
            if stream:
                result.stream = _Body(reply, lambda: self._release(conn))
                transferred = True
            else:
                result.content = reply.read()
            return result
        except http.client.IncompleteRead as error:
            raise ChunkedEncodingError('HTTP response body ended prematurely') from error
        except ssl.SSLError as error:
            raise SSLError(str(error)) from error
        except (TimeoutError, socket.timeout) as error:
            raise (ReadTimeout if connected else ConnectTimeout)(str(error)) from error
        except (OSError, http.client.HTTPException) as error:
            raise ConnectionError(str(error)) from error
        finally:
            if not transferred:
                self._release(conn)

    async def request_async(self, **options):
        work = asyncio.create_task(asyncio.to_thread(self.request_sync, **options))
        try:
            return await asyncio.shield(work)
        except asyncio.CancelledError:
            def release(done):
                if not done.cancelled() and done.exception() is None:
                    stream = getattr(done.result(), 'stream', None)
                    if stream is not None:
                        stream.close()
            work.add_done_callback(release)
            raise
