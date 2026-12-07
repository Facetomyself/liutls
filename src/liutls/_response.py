"""Buffered response adapter; independent of the native transport."""
import codecs
from dataclasses import dataclass
from datetime import timedelta
from http import HTTPStatus
from http.cookiejar import CookieJar
import json
import re
from typing import Optional
from urllib.parse import urljoin

from .exceptions import HTTPError, JSONDecodeError
from .structures import CaseInsensitiveDict


@dataclass(frozen=True)
class TlsInfo:
    version: Optional[str] = None
    cipher: Optional[str] = None
    pq_group: Optional[str] = None
    resumed: bool = False
    alpn: Optional[str] = None
    peer_cert_subject: Optional[str] = None

    @classmethod
    def from_core(cls, core_info):
        if core_info is None:
            return None
        fields = {key: getattr(core_info, key, None) for key in cls.__dataclass_fields__}
        fields['resumed'] = bool(fields['resumed'])
        return cls(**fields)


def _charset(content_type):
    match = re.search(r"charset\s*=\s*['\"]?([^'\"\s;]+)", content_type, re.I)
    if match:
        return match[1]
    for media, default in [('text', 'ISO-8859-1'), ('application/json', 'utf-8')]:
        if media in content_type.lower():
            return default
    return None


def _json_charset(content):
    prefix = content[:4]
    for candidates, encoding in [((codecs.BOM_UTF32_LE, codecs.BOM_UTF32_BE), 'utf-32'),
                                 ((codecs.BOM_UTF8,), 'utf-8-sig'),
                                 ((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE), 'utf-16')]:
        if prefix.startswith(candidates):
            return encoding
    locations = tuple(i for i, byte in enumerate(prefix) if byte == 0)
    return {(): 'utf-8', (0, 2): 'utf-16-be', (1, 3): 'utf-16-le',
            (0, 1, 2): 'utf-32-be', (1, 2, 3): 'utf-32-le'}.get(locations)


class Response:
    def __init__(self):
        self.status_code = 0
        self.reason = self.url = ''
        self.headers = CaseInsensitiveDict()
        self.raw_headers = []
        self.raw = self.encoding = self.request = self.tls_info = self._next = None
        self.history = []
        self.cookies = CookieJar()
        self.elapsed = timedelta()
        self.http_version = 'HTTP/1.1'
        self._content = b''
        self._close_callback = None

    @classmethod
    def from_core(cls, core_resp, request=None, close_callback=None):
        if getattr(core_resp, 'stream', None) is not None:
            raise NotImplementedError('Streaming response adapter is pending')
        if getattr(core_resp, 'cookies', None):
            raise NotImplementedError('Core cookie conversion is pending')
        response = cls()
        response.status_code = int(core_resp.status_code)
        try:
            fallback = HTTPStatus(response.status_code).phrase
        except ValueError:
            fallback = ''
        response.reason = core_resp.reason or fallback
        response.url = str(core_resp.url)
        response.http_version = str(core_resp.http_version)
        response.elapsed = timedelta(milliseconds=float(core_resp.elapsed_ms))
        response.request = request
        response.tls_info = TlsInfo.from_core(getattr(core_resp, 'tls_info', None))
        response.raw_headers = list(core_resp.headers)
        for key, value in response.raw_headers:
            response.headers[key] = f'{response.headers[key]}, {value}' if key in response.headers else value
        response.encoding = _charset(response.headers.get('content-type') or '')
        response._content = bytes(getattr(core_resp, 'content', None) or b'')
        response._close_callback = close_callback
        response.history = [cls.from_core(item, request) for item in (getattr(core_resp, 'history', None) or ())]
        if response.is_redirect:
            from .models import PreparedRequest
            response._next = PreparedRequest()
            response._next.method = request.method if request is not None else 'GET'
            response._next.url = urljoin(response.url, response.headers['location'])
        return response

    def __repr__(self):
        return f'<Response [{self.status_code}]>'

    def __bool__(self):
        return self.ok

    @property
    def ok(self):
        return not 400 <= self.status_code < 600

    @property
    def is_redirect(self):
        return 'location' in self.headers and self.status_code in {301, 302, 303, 307, 308}

    @property
    def is_permanent_redirect(self):
        return self.is_redirect and self.status_code in {301, 308}

    @property
    def next(self):
        return self._next

    @property
    def content(self):
        return self._content

    async def aread(self):
        return self.content

    @property
    def apparent_encoding(self):
        try:
            self.content.decode('utf-8')
        except UnicodeDecodeError:
            return 'latin-1'
        return 'utf-8'

    @property
    def text(self):
        try:
            return self.content.decode(self.encoding or self.apparent_encoding, errors='replace')
        except (LookupError, TypeError):
            return self.content.decode(errors='replace')

    def json(self, **kwargs):
        try:
            if not self.encoding and len(self.content) > 3:
                encoding = _json_charset(self.content)
                if encoding:
                    try:
                        return json.loads(self.content.decode(encoding), **kwargs)
                    except UnicodeDecodeError:
                        pass
            return json.loads(self.text, **kwargs)
        except json.JSONDecodeError as error:
            raise JSONDecodeError(error.msg, error.doc, error.pos, response=self) from error

    @property
    def links(self):
        result = {}
        for address, attributes in re.findall(r"<([^>]+)>([^,]*)", self.headers.get("link") or ""):
            link = {"url": address.strip()}
            for name, value in re.findall(r';\s*([^=\s]+)\s*=\s*"?([^";]+)"?', attributes):
                link[name.strip().lower()] = value.strip()
            result[link.get("rel") or link["url"]] = link
        return result

    def raise_for_status(self):
        if not self.ok:
            category = 'Client' if self.status_code < 500 else 'Server'
            raise HTTPError(f'{self.status_code} {category} Error: {self.reason} for url: {self.url}', response=self)

    def close(self):
        callback = self._close_callback
        self._close_callback = None
        if callback is not None:
            try:
                callback()
            except Exception:
                pass

    async def aclose(self):
        self.close()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.aclose()
