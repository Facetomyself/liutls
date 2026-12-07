"""Mapping types shared by request and response models."""
from collections.abc import Mapping, MutableMapping
from typing import TypeVar

from .status_codes import make_codes

V = TypeVar("V")


class CaseInsensitiveDict(MutableMapping[str, V]):
    """Index by lowercase key while retaining the latest spelling."""

    def __init__(self, data=None, **kwargs):
        self._entries = {}
        self.update(() if data is None else data)
        self.update(kwargs)

    def __getitem__(self, key):
        return self._entries[key.lower()][1]

    def __setitem__(self, key, value):
        self._entries[key.lower()] = key, value

    def __delitem__(self, key):
        del self._entries[key.lower()]

    def __iter__(self):
        for spelling, _ in self._entries.values():
            yield spelling

    def __len__(self):
        return len(self._entries)

    def lower_items(self):
        for key, (_, value) in self._entries.items():
            yield key, value

    def __eq__(self, other):
        if isinstance(other, Mapping):
            return dict(self.lower_items()) == dict(CaseInsensitiveDict(other).lower_items())
        return NotImplemented

    def copy(self):
        return CaseInsensitiveDict(self.items())

    def __repr__(self):
        return repr(dict(self.items()))


class LookupDict(dict):
    """Resolve bracket lookups through attributes, with a default of None."""

    def __init__(self, name=None):
        super().__init__()
        self.name = name

    def __getitem__(self, key):
        return self.get(key)

    def get(self, key, default=None):
        return vars(self).get(key, default)

    def __repr__(self):
        return f"<lookup '{self.name}'>"


codes = make_codes(LookupDict)
__all__ = ["CaseInsensitiveDict", "LookupDict", "codes"]
