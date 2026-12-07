"""Public session lifecycle and transport dispatch."""
from collections.abc import Mapping
from threading import RLock

from ._http1 import Http1Transport
from ._http2 import Http2Transport
from ._http3 import Http3Transport
from ._session_policy import (
    CookieSync, _proxy_layer, merge_proxy_settings, normalize_http_version,
    normalize_timeout, normalize_verify,
)
from .cookies import cookie_to_core_dict, merge_cookies, RequestsCookieJar
from .models import PreparedRequest, Response, _hooks
from .profiles import DEFAULT_IMPERSONATE, SafariProfile, resolve_impersonate
from .structures import CaseInsensitiveDict


class _BaseSession:
    def __init__(self, *, impersonate=DEFAULT_IMPERSONATE, http_version='auto',
                 headers=None, cookies=None, proxies=None, proxy=None, auth=None,
                 params=None, timeout=None, allow_redirects=True, max_redirects=30,
                 verify=True, default_headers=True, hooks=None, trust_env=True,
                 cert=None, stream=False, _core_session=None):
        preset, _ = resolve_impersonate(impersonate)
        self.impersonate = impersonate if isinstance(impersonate, SafariProfile) else preset
        self.http_version = normalize_http_version(http_version)
        self.headers = CaseInsensitiveDict(headers)
        self.proxies = _proxy_layer(proxies, proxy)
        self.auth, self.params, self.timeout = auth, params if params is not None else {}, timeout
        self.verify, self.cert, self.stream = verify, cert, stream
        self.allow_redirects, self.max_redirects = allow_redirects, max_redirects
        self.default_headers, self.trust_env = default_headers, trust_env
        self.hooks = _hooks(hooks)
        self._cookies = CookieSync()
        merge_cookies(self.cookies, cookies)
        self._core = ((Http2Transport() if self.http_version == 'h2' else Http3Transport() if self.http_version in {'h3', 'h3_only'} else Http1Transport())
                      if _core_session is None else _core_session)
        self._lock = RLock()
        self._closed = False

    @property
    def cookies(self):
        return self._cookies.jar

    @cookies.setter
    def cookies(self, value):
        with self._lock:
            self._cookies.replace(value)

    def _prepare(self, method, url, params, data, headers, cookies, files, auth, timeout,
                 allow_redirects, proxies, hooks, stream, verify, cert, json, proxy,
                 impersonate, http_version, default_headers):
        with self._lock:
            if self._closed:
                raise RuntimeError('Session is closed')
            merged_headers = self.headers.copy()
            merged_headers.update(headers or {})
            if isinstance(self.params, Mapping) and isinstance(params, Mapping):
                params = {**self.params, **params}
            elif params is None:
                params = self.params
            callbacks = {event: list(items) for event, items in self.hooks.items()}
            for event, items in _hooks(hooks).items():
                callbacks.setdefault(event, []).extend(items)
            prepared = PreparedRequest()
            prepared.prepare(method=method, url=url, headers=merged_headers, files=files, data=data,
                             params=params, auth=self.auth if auth is None else auth,
                             cookies=cookies, hooks=callbacks, json=json)
            conn, read = normalize_timeout(self.timeout if timeout is None else timeout)
            verify_enabled, ca_path = normalize_verify(self.verify if verify is None else verify)
            settings = merge_proxy_settings(prepared.url, session=self.proxies, request=proxies,
                                            proxy=proxy, trust_env=self.trust_env)
            version = normalize_http_version(self.http_version if http_version is None else http_version)
            preset, overrides = resolve_impersonate(self.impersonate if impersonate is None else impersonate)
            self._cookies.flush(self._core)
            request_cookies = None if cookies is None else [cookie_to_core_dict(c) for c in merge_cookies(RequestsCookieJar(), cookies)]
            options = dict(method=prepared.method, url=prepared.url, headers=list(prepared.headers.items()) or None,
                           body=prepared.body, cookies=request_cookies, proxies=settings, connect_timeout_ms=conn,
                           read_timeout_ms=read, verify=verify_enabled, ca_bundle_path=ca_path,
                           cert=self.cert if cert is None else cert, max_redirects=self.max_redirects,
                           allow_redirects=self.allow_redirects if allow_redirects is None else bool(allow_redirects),
                           stream=self.stream if stream is None else bool(stream),
                           default_headers=self.default_headers if default_headers is None else bool(default_headers),
                           http_version=version,
                           impersonate=preset, profile_overrides=overrides)
            return prepared, options

    def _finish(self, raw, prepared):
        response = Response.from_core(raw, request=prepared)
        with self._lock:
            self._cookies.accept_response(response)
        try:
            for hook in prepared.hooks['response']:
                result = hook(response)
                if result is not None:
                    response = result
        except BaseException:
            response.close()
            raise
        return response

    def _close(self):
        with self._lock:
            if self._closed:
                return
            self._closed = True
            if self._core is not None:
                self._core.close()

    def get(self, url, params=None, **kwargs):
        kwargs.setdefault('allow_redirects', True)
        return self.request('GET', url, params=params, **kwargs)

    def options(self, url, **kwargs):
        kwargs.setdefault('allow_redirects', True)
        return self.request('OPTIONS', url, **kwargs)

    def head(self, url, **kwargs):
        kwargs.setdefault('allow_redirects', False)
        return self.request('HEAD', url, **kwargs)

    def post(self, url, data=None, json=None, **kwargs):
        return self.request('POST', url, data=data, json=json, **kwargs)

    def put(self, url, data=None, **kwargs):
        return self.request('PUT', url, data=data, **kwargs)

    def patch(self, url, data=None, **kwargs):
        return self.request('PATCH', url, data=data, **kwargs)

    def delete(self, url, **kwargs):
        return self.request('DELETE', url, **kwargs)


class Session(_BaseSession):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def close(self):
        self._close()

    def request(self, method, url, params=None, data=None, headers=None, cookies=None,
                files=None, auth=None, timeout=None, allow_redirects=None, proxies=None,
                hooks=None, stream=None, verify=None, cert=None, json=None, proxy=None,
                impersonate=None, http_version=None, default_headers=None):
        prepared, options = self._prepare(method, url, params, data, headers, cookies, files,
                                          auth, timeout, allow_redirects, proxies, hooks, stream,
                                          verify, cert, json, proxy, impersonate, http_version, default_headers)
        return self._finish(self._core.request_sync(**options), prepared)


class AsyncSession(_BaseSession):
    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        await self.close()

    async def close(self):
        self._close()

    async def aclose(self):
        await self.close()

    async def request(self, method, url, params=None, data=None, headers=None, cookies=None,
                      files=None, auth=None, timeout=None, allow_redirects=None, proxies=None,
                      hooks=None, stream=None, verify=None, cert=None, json=None, proxy=None,
                      impersonate=None, http_version=None, default_headers=None):
        prepared, options = self._prepare(method, url, params, data, headers, cookies, files,
                                          auth, timeout, allow_redirects, proxies, hooks, stream,
                                          verify, cert, json, proxy, impersonate, http_version, default_headers)
        return self._finish(await self._core.request_async(**options), prepared)


def session(**kwargs):
    return Session(**kwargs)


__all__ = ['Session', 'AsyncSession', 'session']
