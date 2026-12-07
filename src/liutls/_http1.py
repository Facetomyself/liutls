"""Direct HTTP/1.1 transport powered by the Python standard library."""
import asyncio
import http.client
import socket
import ssl
from threading import RLock
from time import monotonic
from types import SimpleNamespace
from urllib.parse import urljoin, urlsplit, urlunsplit

from .exceptions import ConnectTimeout, ConnectionError, InvalidURL, ProxyError, ReadTimeout, SSLError, TooManyRedirects

_REDIRECT_CODES = {301, 302, 303, 307, 308}
_ENTITY_HEADERS = {'content-length', 'content-type', 'transfer-encoding'}
_ORIGIN_HEADERS = {'authorization', 'cookie', 'host', 'proxy-authorization'}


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
    result['headers'] = [(key, value) for key, value in (options['headers'] or ())
                         if key.lower() not in excluded]
    return result


class _Body:
    def __init__(self, response, release):
        self._response, self._release = response, release

    def next_chunk(self):
        try:
            return self._response.read1(65536) or None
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
    """Direct-only baseline; unsupported routing fails before connecting."""

    def __init__(self):
        self._lock = RLock()
        self._active = set()
        self._closed = False
        self._cookies = False

    def clear_cookies(self):
        self._cookies = False

    def set_cookies(self, rows):
        self._cookies = bool(rows)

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
        while True:
            reply = self._request_once(**options)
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
        parsed = urlsplit(url)
        if proxies and any(k != 'no' and v for k, v in proxies.items()):
            raise ProxyError('Proxy routing requires an explicit transport adapter')
        if str(http_version).lower() not in {'auto', '1', '1.1', 'h1', 'http/1.1'}:
            raise NotImplementedError('The default transport implements HTTP/1.1')
        if cookies or self._cookies:
            raise NotImplementedError('The default transport Cookie policy is pending')
        if cert is not None:
            raise NotImplementedError('The default transport client certificate handling is pending')
        if parsed.scheme not in {'http', 'https'} or not parsed.hostname:
            raise InvalidURL('A valid HTTP origin is required')
        opts = {'port': parsed.port, 'timeout': None if connect_timeout_ms is None else connect_timeout_ms / 1000}
        if parsed.scheme == 'https':
            context = ssl.create_default_context(cafile=ca_bundle_path)
            if not verify:
                context.check_hostname = False
                context.verify_mode = ssl.CERT_NONE
            context.set_alpn_protocols(['http/1.1'])
            conn = http.client.HTTPSConnection(parsed.hostname, context=context, **opts)
        else:
            conn = http.client.HTTPConnection(parsed.hostname, **opts)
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
            path = urlunsplit(('', '', parsed.path or '/', parsed.query, ''))
            conn.request(method, path, body=body, headers={k: v for k, v in (headers or ()) if v is not None})
            reply = conn.getresponse()
            result = SimpleNamespace(status_code=reply.status, reason=reply.reason, url=url,
                                     http_version={10: 'HTTP/1.0', 11: 'HTTP/1.1'}.get(reply.version, 'HTTP/1.1'),
                                     headers=reply.getheaders(), elapsed_ms=(monotonic() - started) * 1000)
            if stream:
                result.stream = _Body(reply, lambda: self._release(conn))
                transferred = True
            else:
                result.content = reply.read()
            return result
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
