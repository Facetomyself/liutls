"""Offline preparation of session settings for a transport adapter."""
import math
import os
from urllib.parse import urlparse
from urllib.request import getproxies, proxy_bypass

from .cookies import RequestsCookieJar, cookie_to_core_dict, merge_cookies


_HTTP_VERSIONS = {
    alias: mode
    for mode, names in {
        'auto': 'auto', 'h1': 'h1 http1 http/1 http/1.1 1.1 1',
        'h2': 'h2 http2 http/2 2', 'h3': 'h3 http3 http/3 3',
        'h3_only': 'h3_only http3_only http/3_only',
    }.items()
    for alias in names.split()
}


def normalize_http_version(version):
    try:
        return _HTTP_VERSIONS[str(version).strip().lower()]
    except KeyError:
        raise ValueError(f"Invalid http_version {version!r}; expected auto, h1, h2, h3 or h3_only") from None


def _proxy_layer(mapping=None, shorthand=None):
    layer = {str(key): str(value) for key, value in (mapping or {}).items() if value is not None}
    if shorthand:
        layer.update(dict.fromkeys(('http', 'https', 'all'), str(shorthand)))
    return layer


def merge_proxy_settings(url, *, session=None, request=None, proxy=None, trust_env=True):
    configured = {}
    if trust_env:
        environment = getproxies()
        if environment:
            host = urlparse(url).hostname
            if not host or not proxy_bypass(host):
                configured.update(environment)
    configured.update(session or {})
    configured.update(_proxy_layer(request, proxy))
    return configured or None


def _milliseconds(value):
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (float, int)) or value <= 0:
        raise ValueError(f'Timeout must be a positive number or None: {value!r}')
    try:
        scaled = float(value) * 1000
    except OverflowError as error:
        raise ValueError('Timeout exceeds the supported range') from error
    if not math.isfinite(scaled):
        raise ValueError('Timeout must fit a finite millisecond value')
    return max(1, round(scaled))


def normalize_timeout(timeout):
    if isinstance(timeout, tuple):
        if len(timeout) != 2:
            raise ValueError('Timeout tuple must contain connect and read values')
        return _milliseconds(timeout[0]), _milliseconds(timeout[1])
    milliseconds = _milliseconds(timeout)
    return milliseconds, milliseconds


def normalize_verify(verify):
    if isinstance(verify, bool):
        return verify, None
    path = os.fspath(verify)
    if not isinstance(path, str) or not path:
        raise ValueError(f'Invalid verify path: {verify!r}')
    return True, path


class CookieSync:
    """Bridge a Python jar and a transport that owns the on-wire state."""

    def __init__(self):
        self.jar = RequestsCookieJar()

    def replace(self, value):
        self.jar = value if isinstance(value, RequestsCookieJar) else merge_cookies(RequestsCookieJar(), value)
        self.jar._dirty = self.jar._cleared = True

    def flush(self, transport):
        if not self.jar._dirty:
            return
        if self.jar._cleared:
            transport.clear_cookies()
        rows = [cookie_to_core_dict(cookie) for cookie in self.jar]
        if rows:
            transport.set_cookies(rows)
        self.jar._dirty = self.jar._cleared = False

    def accept_response(self, response):
        from http.cookiejar import CookieJar
        for item in (*response.history, response):
            for scope in getattr(item, '_cookie_removals', ()):
                try:
                    CookieJar.clear(self.jar, *scope)
                except KeyError:
                    pass
            for cookie in item.cookies:
                CookieJar.set_cookie(self.jar, cookie)
