"""Minimal HTTP/2 transport seam using the optional hyper-h2 package."""
import socket
import ssl
from threading import RLock
from types import SimpleNamespace
from time import monotonic
from urllib.parse import urlsplit

from .exceptions import ConnectionError, ConnectTimeout, InvalidURL, ReadTimeout, SSLError

try:
    from h2.connection import H2Connection
    from h2.config import H2Configuration
    from h2.events import DataReceived, ResponseReceived, StreamEnded, ConnectionTerminated, PushedStreamReceived, TrailersReceived
except ImportError:  # pragma: no cover
    H2Connection = H2Configuration = None


class _BufferedBody:
    def __init__(self, body): self._chunks = [body]; self._closed = False
    def next_chunk(self):
        return None if self._closed or not self._chunks else self._chunks.pop(0)
    async def anext_chunk(self): return self.next_chunk()
    def close(self): self._closed = True; self._chunks.clear()


def _public_headers(headers, max_bytes=65536, max_field_bytes=8192):
    normalized=[]
    for key,value in headers:
        if isinstance(key,bytes): key=key.decode('latin-1')
        if isinstance(value,bytes): value=value.decode('latin-1')
        normalized.append((str(key).lower(),str(value)))
    nominated=set()
    for key,value in normalized:
        if key=='connection':
            tokens=[token.strip().lower() for token in value.split(',') if token.strip()]
            if any(not token or any(not (c.isascii() and (c.isalnum() or c in "!#$%&'*+-.^_`|~")) for c in token) for token in tokens):
                raise ConnectionError('Invalid Connection nominated header token')
            nominated.update(tokens)
    result=[]; total=0
    for key, value in normalized:
        if key.startswith(':'): continue
        if key in _RESPONSE_HOP_BY_HOP or key in nominated: continue
        if not key or any(not (char.isascii() and (char.isalnum() or char in "!#$%&'*+-.^_`|~")) for char in key): raise ConnectionError('Invalid HTTP/2 response header name')
        if isinstance(value, bytes): value=value.decode('latin-1')
        if any(ord(char) in (0,10,13) for char in value): raise ConnectionError('Invalid HTTP/2 response header value')
        try: field_bytes = len(key.encode('ascii')) + len(value.encode('utf-8'))
        except UnicodeEncodeError as error: raise ConnectionError('Invalid HTTP/2 response header encoding') from error
        if field_bytes > max_field_bytes: raise ConnectionError('HTTP/2 response header field exceeds size limit')
        total += field_bytes
        if total > max_bytes: raise ConnectionError('HTTP/2 response headers exceed size limit')
        result.append((str(key), str(value)))
    return result


def _body_frames(connection, stream_id, body):
    if not isinstance(body, (bytes, bytearray, memoryview)):
        raise ConnectionError('HTTP/2 request body must be bytes-like')
    try: data = bytes(body)
    except (TypeError, ValueError, BufferError) as error: raise ConnectionError('HTTP/2 request body could not be materialized') from error
    offset = 0
    while offset < len(data):
        try: window = connection.local_flow_control_window(stream_id)
        except Exception as error: raise ConnectionError('HTTP/2 flow window lookup failed') from error
        try: frame_size = connection.max_outbound_frame_size
        except Exception as error: raise ConnectionError('HTTP/2 frame size lookup failed') from error
        if not isinstance(window,int) or not isinstance(frame_size,int) or window < 0 or frame_size <= 0:
            raise ConnectionError('HTTP/2 flow-control configuration is invalid')
        frame = min(window, frame_size, len(data) - offset)
        if frame <= 0:
            raise ConnectionError('HTTP/2 request body is blocked by flow control')
        offset += frame
        try: connection.send_data(stream_id, data[offset-frame:offset], end_stream=offset == len(data))
        except Exception as error: raise ConnectionError('HTTP/2 request body frame encoding failed') from error
    if not data:
        connection.end_stream(stream_id)


def _pseudo_headers(method, parsed):
    method = str(method).upper()
    if not method or any(ord(char) < 33 or ord(char) > 126 for char in method):
        raise InvalidURL('Invalid HTTP/2 method token')
    if str(parsed.scheme).lower() != 'https' or not parsed.hostname or parsed.username is not None or parsed.password is not None:
        raise InvalidURL('HTTP/2 URL must contain a clean HTTPS authority')
    try:
        authority = parsed.netloc
        if parsed.port == 443 and authority.endswith(':443'):
            authority = authority[:-4]
        if not authority: raise InvalidURL('HTTP/2 authority is required')
        if parsed.port is not None and not 1 <= parsed.port <= 65535: raise InvalidURL('Invalid HTTP/2 port')
        if any(ord(char) < 33 or ord(char) > 126 for char in authority): raise InvalidURL('Invalid HTTP/2 authority characters')
        if len(authority.encode('ascii')) > 255: raise InvalidURL('HTTP/2 authority is too long')
        if ':' in parsed.hostname and not authority.startswith('['): raise InvalidURL('Invalid IPv6 authority')
    except (AttributeError, ValueError) as error: raise InvalidURL('Invalid HTTP/2 authority') from error
    if getattr(parsed, 'fragment', ''): raise InvalidURL('HTTP/2 path cannot contain a fragment')
    path = (parsed.path or '/') + (('?' + parsed.query) if parsed.query else '')
    if not path.startswith('/'): raise InvalidURL('HTTP/2 path must be origin-form')
    if any(ord(char) < 32 for char in path): raise InvalidURL('Invalid HTTP/2 path characters')
    if '#' in path: raise InvalidURL('HTTP/2 path cannot contain fragment delimiter')
    return [(':method', method), (':authority', authority), (':scheme', 'https'), (':path', path)]


_HOP_BY_HOP = {'connection','keep-alive','proxy-connection','transfer-encoding','upgrade','trailer'}
_RESPONSE_HOP_BY_HOP = _HOP_BY_HOP | {'te'}


def _request_headers(headers, max_bytes=65536, max_field_bytes=8192):
    result=[]; total=0
    for key, value in headers or ():
        if value is None: continue
        if isinstance(key, bytes): key=key.decode('latin-1')
        if isinstance(value, bytes): value=value.decode('latin-1')
        key=str(key).lower(); value=str(value)
        try: value.encode('utf-8')
        except UnicodeEncodeError as error: raise ConnectionError('Invalid HTTP/2 request header value') from error
        if key.startswith(':'):
            raise ConnectionError('HTTP/2 request pseudo-headers are transport-owned')
        if key in _HOP_BY_HOP:
            raise ConnectionError(f'HTTP/2 forbids hop-by-hop header: {key}')
        if key == 'te' and value.lower() != 'trailers':
            raise ConnectionError('HTTP/2 TE only permits trailers')
        if not key or any(not (c.isascii() and (c.isalnum() or c in "!#$%&'*+-.^_`|~")) for c in key): raise ConnectionError('Invalid HTTP/2 request header name')
        if any(ord(c) in (0,10,13) for c in value): raise ConnectionError('Invalid HTTP/2 request header value')
        field_bytes=len(key.encode('ascii'))+len(value.encode('utf-8'))
        if field_bytes>max_field_bytes or total+field_bytes>max_bytes: raise ConnectionError('HTTP/2 request headers exceed size limit')
        total+=field_bytes; result.append((key,value))
    return result


def _validate_content_length(headers, body_length):
    if any(key != key.strip() for key, _ in headers): raise ConnectionError('Invalid HTTP/2 Content-Length field name')
    values=[value for key,value in headers if key.lower()=='content-length']
    if not values: return
    if any(value != value.strip() or not value.isascii() or not value.isdigit() for value in values):
        raise ConnectionError('Invalid HTTP/2 Content-Length')
    try: declared={int(value) for value in values}
    except (ValueError, OverflowError) as error: raise ConnectionError('Invalid HTTP/2 Content-Length') from error
    if any(value > 2**63-1 for value in declared): raise ConnectionError('HTTP/2 Content-Length is too large')
    if len(declared)!=1 or next(iter(declared)) != body_length: raise ConnectionError('HTTP/2 Content-Length does not match body')


def _parse_status(headers):
    values = [value for key, value in headers if key == ':status']
    if len(values) != 1:
        raise ConnectionError('HTTP/2 response must contain exactly one :status')
    try:
        status = int(values[0])
    except (TypeError, ValueError) as error:
        raise ConnectionError('Invalid HTTP/2 response status') from error
    if not 100 <= status <= 599:
        raise ConnectionError('HTTP/2 response status is outside the valid range')
    return status


class Http2Transport:
    """HTTP/2 baseline for direct HTTPS requests; proxy and streaming are explicit gaps."""
    def __init__(self): self._closed = False; self._sockets = set(); self._lock = RLock(); self._origins = set(); self.last_close_reason = None
    @staticmethod
    def origin_key(url):
        try: parsed = urlsplit(url); host = parsed.hostname; port = parsed.port
        except ValueError as error: raise ConnectionError('Invalid HTTP/2 origin key URL') from error
        scheme=str(parsed.scheme).lower()
        if any(ord(c)<33 or ord(c)>126 for c in scheme): raise ConnectionError('Invalid HTTP/2 origin scheme')
        if scheme != 'https' or not host or parsed.username is not None or parsed.password is not None or parsed.fragment:
            raise ConnectionError('HTTP/2 origin key requires clean HTTPS URL')
        if any(ord(c)<33 or ord(c)>126 for c in host): raise ConnectionError('Invalid HTTP/2 origin host')
        if not parsed.netloc or '@' in parsed.netloc or host.lower() not in parsed.netloc.lower(): raise ConnectionError('Invalid HTTP/2 origin netloc')
        if ':' in host and not parsed.netloc.startswith('['): raise ConnectionError('HTTP/2 IPv6 origin netloc must be bracketed')
        if parsed.port is not None and not parsed.netloc.endswith(f':{parsed.port}'): raise ConnectionError('HTTP/2 origin port does not match netloc')
        if port is not None and not 1 <= port <= 65535: raise ConnectionError('Invalid HTTP/2 origin key port')
        if '%' in host: raise ConnectionError('HTTP/2 origin key does not support IPv6 zone identifiers')
        return str(parsed.scheme).lower(), host.lower(), port or 443

    @staticmethod
    def pool_key(url, verify=True, ca_bundle_path=None, proxy=None, profile=None):
        if not isinstance(verify,bool): raise ConnectionError('HTTP/2 pool verify partition must be bool')
        normalized_proxy = proxy
        if isinstance(proxy,str):
            normalized_proxy=proxy.strip().lower().rstrip('/')
            if any(ord(char)<33 or ord(char)>126 for char in normalized_proxy): raise ConnectionError('Invalid HTTP/2 pool proxy key')
            if '@' in normalized_proxy or any(char in normalized_proxy for char in ('?','#')): raise ConnectionError('HTTP/2 pool proxy key contains URL delimiters')

        if hasattr(profile,'value') and not isinstance(profile.value,str): raise ConnectionError('Invalid HTTP/2 pool profile identity')
        normalized_profile=profile.value if hasattr(profile,'value') and isinstance(profile.value,str) else profile
        if isinstance(normalized_profile,str):
            normalized_profile=normalized_profile.strip()
            if not normalized_profile or len(normalized_profile)>255 or any(ord(char)<33 or ord(char)>126 for char in normalized_profile): raise ConnectionError('Invalid HTTP/2 pool profile key')
        normalized_ca = ca_bundle_path
        if ca_bundle_path is not None and not isinstance(ca_bundle_path,str): raise ConnectionError('HTTP/2 pool CA key must be string or None')
        if isinstance(ca_bundle_path,str):
            normalized_ca=ca_bundle_path.strip()
            if any(ord(char)<32 for char in normalized_ca): raise ConnectionError('Invalid HTTP/2 CA bundle key')
        key=(Http2Transport.origin_key(url), bool(verify), normalized_ca, normalized_proxy, normalized_profile)
        try: hash(key)
        except TypeError as error: raise ConnectionError('HTTP/2 pool key values must be hashable') from error
        return key

    def close(self):
        with self._lock:
            self._closed = True
            self.last_close_reason = self.last_close_reason or 'transport_close'
            sockets, self._sockets = list(self._sockets), set()
            self._origins.clear()
        for sock in sockets: sock.close()
    def request_sync(self, *, method, url, headers, body, proxies, verify, ca_bundle_path,
                     connect_timeout_ms, read_timeout_ms, stream=False, **kwargs):
        if H2Connection is None: raise ImportError('HTTP/2 support requires the h2 package')
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or not parsed.hostname: raise ConnectionError('HTTP/2 requires an HTTPS origin')
        if proxies: raise ConnectionError('HTTP/2 proxy routing is pending')
        # The current adapter buffers wire DATA, then exposes one replayable stream chunk.
        # This preserves the public stream lifecycle while flow-control scheduling evolves.
        try:
            context = ssl.create_default_context(cafile=ca_bundle_path) if verify else ssl._create_unverified_context()
            context.set_alpn_protocols(['h2'])
        except (OSError, ValueError) as error:
            raise SSLError('HTTP/2 TLS setup failed') from error
        try:
            sock = socket.create_connection((parsed.hostname, parsed.port or 443), None if connect_timeout_ms is None else connect_timeout_ms / 1000)
        except (OSError, TimeoutError, socket.timeout) as error:
            raise ConnectTimeout(str(error)) from error
        with self._lock:
            if self._closed:
                sock.close(); raise ConnectionError('HTTP/2 transport is closed')
            self._sockets.add(sock)
            self._origins.add(self.origin_key(url))
        raw_sock = sock
        try:
            try:
                sock = context.wrap_socket(sock, server_hostname=parsed.hostname)
            except ssl.SSLError as error:
                raise SSLError(str(error)) from error
            except OSError as error:
                raise ConnectionError(str(error)) from error
            with self._lock:
                if self._closed:
                    sock.close()
                    raise ConnectionError('HTTP/2 transport is closed')
                self._sockets.discard(raw_sock)
                self._sockets.add(sock)
            if sock.selected_alpn_protocol() != 'h2':
                self.last_close_reason = 'alpn_mismatch'
                raise ConnectionError('HTTP/2 ALPN negotiation failed')
            configuration = H2Configuration(client_side=True, header_encoding='utf-8')
            connection = H2Connection(config=configuration); connection.initiate_connection()
            try: sock.sendall(connection.data_to_send())
            except (OSError, ssl.SSLError) as error: raise ConnectionError(str(error)) from error
            stream_id = connection.get_next_available_stream_id()
            pseudo = _pseudo_headers(method, parsed)
            connection.send_headers(stream_id, pseudo + [(k, v) for k, v in _request_headers((item for item in (headers or ()) if item[1] is not None))], end_stream=body is None)
            if body is not None: _body_frames(connection, stream_id, body)
            try: sock.sendall(connection.data_to_send())
            except (OSError, ssl.SSLError) as error: raise ConnectionError(str(error)) from error
            status=0; response_headers=[]; chunks=[]; started=monotonic(); ended=False
            while not ended:
                try:
                    data=sock.recv(65536)
                except (TimeoutError, socket.timeout) as error:
                    self.last_close_reason = 'read_timeout'
                    raise ReadTimeout(str(error)) from error
                except OSError as error:
                    self.last_close_reason = 'read_error'
                    raise ConnectionError(str(error)) from error
                if not data:
                    self.last_close_reason = 'peer_eof'
                    raise ConnectionError('HTTP/2 peer closed before stream end')
                for event in connection.receive_data(data):
                    if isinstance(event, ResponseReceived) and event.stream_id == stream_id:
                        block=list(event.headers)
                        try: block_status=_parse_status(block)
                        except ConnectionError:
                            self.last_close_reason='invalid_status'; raise
                        if status == 0 or block_status >= 200:
                            response_headers=block; status=block_status
                        elif block_status < 200:
                            self.last_close_reason = self.last_close_reason or 'informational_status'
                    elif isinstance(event, DataReceived):
                        try:
                            connection.acknowledge_received_data(event.flow_controlled_length, event.stream_id)
                        except Exception as error:
                            self.last_close_reason='flow_control_error'
                            raise ConnectionError('HTTP/2 flow-control acknowledgment failed') from error
                        if event.stream_id == stream_id:
                            chunks.append(event.data)
                    elif isinstance(event, TrailersReceived) and event.stream_id == stream_id:
                        if status < 200:
                            self.last_close_reason='trailers_before_final'
                            raise ConnectionError('HTTP/2 trailers arrived before final response')
                        response_headers.extend((key, value) for key, value in event.headers if not key.startswith(':'))
                    elif isinstance(event, ConnectionTerminated):
                        self.last_close_reason='goaway'
                        raise ConnectionError(f'HTTP/2 connection terminated: {event.error_code}')
                    elif isinstance(event, PushedStreamReceived):
                        self.last_close_reason = self.last_close_reason or 'server_push_ignored'
                    elif hasattr(event, 'stream_id') and event.stream_id not in {stream_id, 0}:
                        self.last_close_reason = self.last_close_reason or 'non_target_stream_event'
                    elif isinstance(event, StreamEnded) and event.stream_id == stream_id: ended=True
                pending = connection.data_to_send()
                if pending and not ended:
                    try: sock.sendall(pending)
                    except ssl.SSLEOFError:
                        break
            if status == 0:
                self.last_close_reason = 'missing_response_headers'
                raise ConnectionError('HTTP/2 stream ended without response headers')
            _validate_content_length(response_headers, sum(len(chunk) for chunk in chunks))
            return SimpleNamespace(status_code=status, reason='', url=url, http_version='HTTP/2', headers=_public_headers(response_headers), content=None if stream else b''.join(chunks), stream=_BufferedBody(b''.join(chunks)) if stream else None, elapsed_ms=(monotonic()-started)*1000, cookies=[])
        finally:
            try: sock.close()
            finally:
                if sock is not raw_sock:
                    try: raw_sock.close()
                    except OSError: pass
                with self._lock:
                    self._sockets.discard(raw_sock)
                    self._sockets.discard(sock)
                    if not self._sockets: self._origins.clear()
    async def request_async(self, **kwargs):
        import asyncio
        task = asyncio.create_task(asyncio.to_thread(self.request_sync, **kwargs))
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            self.last_close_reason = 'cancelled'
            self.close()
            raise
