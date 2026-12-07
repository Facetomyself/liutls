"""Cookie container and data-only adapters for the transport boundary."""
from collections.abc import Mapping, MutableMapping
from copy import copy
from http.cookiejar import Cookie, CookieJar


class CookieConflictError(RuntimeError):
    """A name resolves to multiple scoped cookies."""


def create_cookie(name, value, **kwargs):
    fields = dict(name=name, value=value, version=0, port=None, domain='', path='/',
                  secure=False, expires=None, discard=True, comment=None,
                  comment_url=None, rest={'HttpOnly': None}, rfc2109=False)
    unexpected = sorted(kwargs.keys() - fields.keys())
    if unexpected:
        raise TypeError(f'create_cookie() got unexpected keyword arguments: {unexpected}')
    fields.update(kwargs)
    for scope in ('port', 'domain', 'path'):
        fields[f'{scope}_specified'] = bool(fields[scope])
    fields['domain_initial_dot'] = bool(fields['domain']) and fields['domain'].startswith('.')
    if fields['expires'] is not None:
        fields['discard'] = False
    return Cookie(**fields)


def _scoped(jar, domain=None, path=None):
    return (c for c in jar if (domain is None or c.domain == domain)
            and (path is None or c.path == path))


def remove_cookie_by_name(cookiejar, name, domain=None, path=None):
    matches = [(c.domain, c.path, c.name) for c in _scoped(cookiejar, domain, path) if c.name == name]
    for scope in matches:
        cookiejar.clear(*scope)


class RequestsCookieJar(CookieJar, MutableMapping):
    def __init__(self, policy=None):
        super().__init__(policy)
        self._dirty = self._cleared = False
        self._on_change = None

    def _mark_dirty(self, cleared=False):
        self._dirty = True
        self._cleared |= cleared
        if self._on_change is not None:
            self._on_change()

    def _find_no_duplicates(self, name, domain=None, path=None):
        matches = (c for c in _scoped(self, domain, path) if c.name == name)
        first = next(matches, None)
        if first is None:
            raise KeyError(f'name={name!r}, domain={domain!r}, path={path!r}')
        if next(matches, None) is not None:
            raise CookieConflictError(f'There are multiple cookies with name, {name!r}')
        return first.value or ''

    def get(self, name, default=None, domain=None, path=None):
        try:
            return self._find_no_duplicates(name, domain, path)
        except KeyError:
            return default

    def set(self, name, value, **kwargs):
        if value is None:
            remove_cookie_by_name(self, name, kwargs.get('domain'), kwargs.get('path'))
            self._mark_dirty(cleared=True)
            return None
        cookie = create_cookie(name, str(value), **kwargs)
        self.set_cookie(cookie)
        return cookie

    def set_cookie(self, cookie, *args, **kwargs):
        if isinstance(cookie.value, str) and cookie.value.startswith('"') and cookie.value.endswith('"'):
            cookie.value = cookie.value.replace('\\"', '')
        super().set_cookie(cookie, *args, **kwargs)
        self._mark_dirty()

    def clear(self, domain=None, path=None, name=None):
        super().clear(domain, path, name)
        self._mark_dirty(cleared=True)

    def iterkeys(self):
        return (cookie.name for cookie in self)

    def itervalues(self):
        return (cookie.value or '' for cookie in self)

    def iteritems(self):
        return ((cookie.name, cookie.value or '') for cookie in self)

    def keys(self):
        return list(self.iterkeys())

    def values(self):
        return list(self.itervalues())

    def items(self):
        return list(self.iteritems())

    def list_domains(self):
        return list(dict.fromkeys(cookie.domain for cookie in self))

    def list_paths(self):
        return list(dict.fromkeys(cookie.path for cookie in self))

    def multiple_domains(self):
        # The archived API returns true for a repeated domain.
        domains = [cookie.domain for cookie in self if cookie.domain is not None]
        return len(set(domains)) < len(domains)

    def get_dict(self, domain=None, path=None):
        return {c.name: c.value or '' for c in _scoped(self, domain, path)}

    def __contains__(self, name):
        return isinstance(name, str) and any(c.name == name for c in self)

    def __getitem__(self, name):
        return self._find_no_duplicates(name)

    def __setitem__(self, name, value):
        self.set(name, value)

    def __delitem__(self, name):
        self.set(name, None)

    def update(self, other=(), **kwargs):
        if isinstance(other, CookieJar):
            for cookie in list(other):
                self.set_cookie(copy(cookie))
        else:
            for name, value in (other.items() if isinstance(other, Mapping) else other):
                self.set(name, value)
        for name, value in kwargs.items():
            self.set(name, value)

    def copy(self):
        clone = RequestsCookieJar(self._policy)
        clone.update(self)
        clone._dirty = clone._cleared = False
        return clone

    def __repr__(self):
        contents = ', '.join(f'<Cookie {c.name}={c.value} for {c.domain}{c.path}>' for c in self)
        return f'<RequestsCookieJar[{contents}]>'


def cookiejar_from_dict(cookie_dict, cookiejar=None, overwrite=True):
    jar = RequestsCookieJar() if cookiejar is None else cookiejar
    existing = set(c.name for c in jar)
    for key, value in (cookie_dict or {}).items():
        if overwrite or key not in existing:
            jar.set_cookie(create_cookie(key, value))
    return jar


def merge_cookies(cookiejar, cookies):
    if isinstance(cookies, Mapping):
        return cookiejar_from_dict(cookies, cookiejar)
    if isinstance(cookies, CookieJar):
        cookiejar.update(cookies)
    return cookiejar


def cookie_to_core_dict(cookie):
    attrs = {k.lower(): v for k, v in cookie._rest.items()}
    site = attrs.get('samesite')
    return dict(name=cookie.name, value=cookie.value or '', domain=cookie.domain or '',
                path=cookie.path or '/', secure=bool(cookie.secure),
                http_only=attrs.get('httponly', False) is not False,
                expires=None if cookie.expires is None else int(cookie.expires),
                same_site=None if site is None else str(site))


def core_cookie_to_stdlib(core_cookie):
    if isinstance(core_cookie, Mapping):
        getter = core_cookie.get
        name, value = core_cookie['name'], core_cookie['value']
    else:
        getter = lambda key, default=None: getattr(core_cookie, key, default)
        name, value = core_cookie.name, core_cookie.value
    attrs = {}
    if getter('http_only'):
        attrs['HttpOnly'] = None
    site = getter('same_site')
    if site is not None:
        attrs['SameSite'] = site
    return create_cookie(name, value, domain=getter('domain') or '', path=getter('path') or '/',
                         secure=bool(getter('secure')), expires=getter('expires'), rest=attrs)


__all__ = ['CookieConflictError', 'RequestsCookieJar', 'create_cookie', 'remove_cookie_by_name',
           'cookiejar_from_dict', 'merge_cookies', 'cookie_to_core_dict', 'core_cookie_to_stdlib']
