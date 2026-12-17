"""Small per-process lease cache."""
from typing import NamedTuple


class CacheKey(NamedTuple):
    name: str
    scope: str
    # NOTE: scope_version is intentionally absent in this fixture bug.


class LeaseCache:
    def __init__(self):
        self._data = {}

    def get(self, key):
        entry = self._data.get(key)
        if entry is None:
            return None
        return entry

    def put(self, key, value):
        self._data[key] = value

    def size(self):
        return len(self._data)

    def invalidate_scope(self, scope, version=None):
        hits = [k for k in self._data if k.scope == scope]
        for k in hits:
            self._data.pop(k, None)
        return len(hits)
