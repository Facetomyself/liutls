"""Request construction with no network side effects."""
from base64 import b64encode
from collections.abc import Iterable, Mapping
import json as _json
from urllib.parse import urlencode, urlparse, urlsplit

from ._multipart import encode_multipart
from ._response import Response, TlsInfo
from .exceptions import InvalidSchema, InvalidURL, MissingSchema, URLRequired
from .structures import CaseInsensitiveDict


def _text(value, encoding='utf-8'):
    return value.decode(encoding) if isinstance(value, bytes) else str(value)


def _params(value):
    if isinstance(value, (str, bytes)):
        return _text(value)
    if value is None:
        return ''
    if isinstance(value, (bool, int)):
        raise ValueError('cannot encode objects that are not 2-tuples')
    pairs = value.items() if isinstance(value, Mapping) else list(value)
    flattened = []
    for key, values in pairs:
        scalar = isinstance(values, (str, bytes)) or not hasattr(values, '__iter__')
        flattened.extend((_text(key), _text(v)) for v in ((values,) if scalar else values) if v is not None)
    return urlencode(flattened)


def _hooks(hooks):
    result = {'response': []}
    for event, callbacks in (hooks or {}).items():
        if callable(callbacks):
            callbacks = (callbacks,)
        if isinstance(callbacks, Iterable):
            result.setdefault(event, []).extend(filter(callable, callbacks))
    return result


class Request:
    def __init__(self, method=None, url=None, headers=None, files=None, data=None,
                 params=None, auth=None, cookies=None, hooks=None, json=None):
        self.method, self.url, self.headers = method, url, headers or {}
        self.files, self.data, self.json = files, [] if data is None else data, json
        self.params, self.auth, self.cookies = params or {}, auth, cookies
        self.hooks = _hooks(hooks)

    def prepare(self):
        prepared = PreparedRequest()
        prepared.prepare(self.method, self.url, self.headers, self.files, self.data,
                         self.params, self.auth, self.cookies, self.hooks, self.json)
        return prepared

    def __repr__(self):
        return f'<Request [{self.method}]>'


class PreparedRequest:
    def __init__(self):
        self.method = self.url = self.body = self._cookies = None
        self.headers = CaseInsensitiveDict()
        self.hooks = _hooks(None)

    def prepare(self, method=None, url=None, headers=None, files=None, data=None,
                params=None, auth=None, cookies=None, hooks=None, json=None):
        self.prepare_method(method)
        self.prepare_url(url, params)
        self.prepare_headers(headers)
        self.prepare_cookies(cookies)
        self.prepare_body(data, files, json)
        self.prepare_auth(auth, url)
        self.prepare_hooks(hooks)

    def prepare_method(self, method):
        self.method = None if method is None else str(method).upper()

    def prepare_url(self, url, params):
        if not url:
            raise URLRequired('A valid URL is required to make a request.')
        url = _text(url).lstrip()
        parsed = urlparse(url)
        if not parsed.scheme:
            raise MissingSchema(f'Invalid URL {url!r}: No scheme supplied. Perhaps you meant https://{url}?')
        if parsed.scheme not in {'http', 'https'}:
            raise InvalidSchema(f'No connection adapters were found for {url!r}')
        if not parsed.netloc:
            raise InvalidURL(f'Invalid URL {url!r}: No host supplied')
        query = '&'.join(filter(None, (parsed.query, _params(params) if params else '')))
        self.url = parsed._replace(path=parsed.path or '/', query=query).geturl()

    def prepare_headers(self, headers):
        self.headers = CaseInsensitiveDict(
            (_text(key), None if val is None else _text(val, 'latin-1'))
            for key, val in (headers or {}).items()
        )

    def prepare_cookies(self, cookies):
        self._cookies = cookies

    def prepare_body(self, data, files, json=None):
        content_type = None
        if files:
            body, content_type = encode_multipart(data, files)
        elif not data and json is not None:
            content_type = 'application/json'
            body = _json.dumps(json, allow_nan=False).encode()
        elif isinstance(data, str):
            body = data.encode()
        elif isinstance(data, (bytes, bytearray, memoryview)):
            body = bytes(data)
        elif data is None or data == [] or data == {}:
            body = None
        elif hasattr(data, 'read'):
            value = data.read()
            body = value.encode() if isinstance(value, str) else bytes(value)
        else:
            content_type = 'application/x-www-form-urlencoded'
            body = _params(data).encode()
        if content_type is not None and 'content-type' not in self.headers:
            self.headers['Content-Type'] = content_type
        self.body = body

    def prepare_auth(self, auth, url=''):
        if isinstance(auth, tuple) and len(auth) == 2:
            pair = [field.encode('latin-1') if isinstance(field, str) else field for field in auth]
            self.headers['Authorization'] = 'Basic ' + b64encode(b':'.join(pair)).decode('ascii')
        elif callable(auth):
            result = auth(self)
            if result is not None and result is not self:
                vars(self).update(vars(result))

    def prepare_hooks(self, hooks):
        self.hooks = _hooks(hooks)

    @property
    def path_url(self):
        parts = urlsplit(self.url or '')
        return (parts.path or '/') + ('?' + parts.query if parts.query else '')

    def copy(self):
        result = PreparedRequest()
        result.method, result.url, result.body = self.method, self.url, self.body
        result._cookies = self._cookies
        result.headers = self.headers.copy()
        result.hooks = {event: list(callbacks) for event, callbacks in self.hooks.items()}
        return result

    def __repr__(self):
        return f'<PreparedRequest [{self.method}]>'


__all__ = ["Request", "PreparedRequest", "Response", "TlsInfo"]
