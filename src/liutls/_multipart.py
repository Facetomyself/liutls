"""Offline multipart/form-data serialization."""
from collections.abc import Mapping
from mimetypes import guess_type
from os.path import basename
from uuid import uuid4

from .exceptions import InvalidHeader


def _items(source):
    if isinstance(source, (str, bytes, bool, int)):
        raise ValueError('cannot encode objects that are not 2-tuples')
    return source.items() if isinstance(source, Mapping) else source


def _header_line(text):
    if '\r' in text or '\n' in text:
        raise InvalidHeader('Multipart header contains a line break')
    return text.encode('utf-8')


def _payload(value):
    if hasattr(value, 'read'):
        value = value.read()
    if isinstance(value, str):
        return value.encode('utf-8')
    if isinstance(value, (bytes, bytearray, memoryview)):
        return bytes(value)
    raise TypeError(f'Unsupported file data type: {type(value).__name__}')


def encode_multipart(fields, files):
    boundary = uuid4().hex
    marker = b'--' + boundary.encode('ascii')
    chunks = []

    def append_part(name, payload, filename=None, content_type=None, headers=None):
        disposition = f'Content-Disposition: form-data; name="{name}"'
        if filename is not None:
            disposition += f'; filename="{filename}"'
        lines = [marker, _header_line(disposition)]
        if content_type:
            lines.append(_header_line(f'Content-Type: {content_type}'))
        for key, value in (headers or {}).items():
            lines.append(_header_line(f'{key}: {value}'))
        chunks.extend((b'\r\n'.join(lines), b'\r\n\r\n', payload, b'\r\n'))

    for name, values in _items(fields or ()):
        items = (values,) if isinstance(values, (str, bytes)) or not hasattr(values, '__iter__') else values
        for item in items:
            if item is not None:
                append_part(name, item if isinstance(item, bytes) else str(item).encode('utf-8'))

    for name, spec in _items(files):
        media, headers = None, None
        if isinstance(spec, (tuple, list)):
            if len(spec) not in (2, 3, 4):
                raise ValueError('files tuple must have 2, 3, or 4 elements: (filename, data[, content_type[, headers]])')
            filename, data, *options = spec
            media, headers = (options + [None, None])[:2]
        else:
            data = spec
            hint = getattr(data, 'name', None)
            if isinstance(hint, bytes):
                hint = hint.decode('utf-8')
            filename = basename(hint) if isinstance(hint, str) else str(name)
        if media is None and filename:
            media = guess_type(filename)[0]
        append_part(name, _payload(data), filename, media, headers)

    chunks.append(marker + b'--\r\n')
    return b''.join(chunks), f'multipart/form-data; boundary={boundary}'
