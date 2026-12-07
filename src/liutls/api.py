"""One-shot HTTP helpers with explicit session ownership."""
from .sessions import Session

_SESSION_ONLY = frozenset({'trust_env', 'max_redirects'})
_SESSION_SETTINGS = _SESSION_ONLY | {'impersonate', 'http_version', 'default_headers', 'verify'}


def request(method, url, **kwargs):
    session = Session(**{key: value for key, value in kwargs.items() if key in _SESSION_SETTINGS})
    options = {key: value for key, value in kwargs.items() if key not in _SESSION_ONLY}
    if not options.get('stream'):
        with session:
            return session.request(method=method, url=url, **options)

    try:
        response = session.request(method=method, url=url, **options)
        previous = response._close_callback

        def release_session():
            try:
                if previous is not None:
                    previous()
            finally:
                session.close()

        response._close_callback = release_session
        return response
    except BaseException:
        session.close()
        raise


def get(url, params=None, **kwargs):
    kwargs.setdefault('allow_redirects', True)
    return request('GET', url, params=params, **kwargs)


def options(url, **kwargs):
    kwargs.setdefault('allow_redirects', True)
    return request('OPTIONS', url, **kwargs)


def head(url, **kwargs):
    kwargs.setdefault('allow_redirects', False)
    return request('HEAD', url, **kwargs)


def post(url, data=None, json=None, **kwargs):
    return request('POST', url, data=data, json=json, **kwargs)


def put(url, data=None, **kwargs):
    return request('PUT', url, data=data, **kwargs)


def patch(url, data=None, **kwargs):
    return request('PATCH', url, data=data, **kwargs)


def delete(url, **kwargs):
    return request('DELETE', url, **kwargs)


__all__ = ['request', 'get', 'options', 'head', 'post', 'put', 'patch', 'delete']
