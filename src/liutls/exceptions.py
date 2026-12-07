"""Public exception types and request/response context handling."""
import json


class RequestException(OSError):
    def __init__(self, *args, request=None, response=None, **kwargs):
        self.response = response
        self.request = getattr(response, 'request', None) if request is None else request
        super().__init__(*args, **kwargs)


class InvalidJSONError(RequestException):
    pass


class JSONDecodeError(InvalidJSONError, json.JSONDecodeError):
    def __init__(self, *args, **kwargs):
        json.JSONDecodeError.__init__(self, *args)
        RequestException.__init__(self, *self.args, **kwargs)

    def __reduce__(self):
        return type(self), (self.msg, self.doc, self.pos)


class HTTPError(RequestException):
    pass


class ConnectionError(RequestException):
    pass


class ProxyError(ConnectionError):
    pass


class SSLError(ConnectionError):
    pass


class QuicProtocolError(ConnectionError):
    pass


class Timeout(RequestException):
    pass


class ConnectTimeout(ConnectionError, Timeout):
    pass


class ReadTimeout(Timeout):
    pass


class URLRequired(RequestException):
    pass


class TooManyRedirects(RequestException):
    pass


class MissingSchema(RequestException, ValueError):
    pass


class InvalidSchema(RequestException, ValueError):
    pass


class InvalidURL(RequestException, ValueError):
    pass


class InvalidHeader(RequestException, ValueError):
    pass


class InvalidProxyURL(InvalidURL):
    pass


class ChunkedEncodingError(RequestException):
    pass


class ContentDecodingError(RequestException):
    pass


class StreamConsumedError(RequestException, TypeError):
    pass


class RetryError(RequestException):
    pass


class UnrewindableBodyError(RequestException):
    pass


class RequestsWarning(Warning):
    pass


class FileModeWarning(RequestsWarning, DeprecationWarning):
    pass


class RequestsDependencyWarning(RequestsWarning):
    pass


__all__ = [
    'RequestException', 'InvalidJSONError', 'JSONDecodeError', 'HTTPError',
    'ConnectionError', 'ProxyError', 'SSLError', 'QuicProtocolError', 'Timeout',
    'ConnectTimeout', 'ReadTimeout', 'URLRequired', 'TooManyRedirects',
    'MissingSchema', 'InvalidSchema', 'InvalidURL', 'InvalidHeader',
    'InvalidProxyURL', 'ChunkedEncodingError', 'ContentDecodingError',
    'StreamConsumedError', 'RetryError', 'UnrewindableBodyError',
    'RequestsWarning', 'FileModeWarning', 'RequestsDependencyWarning',
]
