"""Lease router: resolves a scope to its current LeaseLimit."""
from .cache import CacheKey, LeaseCache
from .quota import LeaseLimit


class Backend:
    """Toy backend returning the configured value for a scope version."""
    def __init__(self, limits):
        self.limits = limits

    def fetch(self, scope: str, scope_version: int) -> int:
        return self.limits[(scope, scope_version)]


class LeaseRouter:
    def __init__(self, name: str, backend: Backend, cache: LeaseCache | None = None):
        self.name = name
        self.backend = backend
        self.cache = cache or LeaseCache()

    def resolve_limit(self, scope: str, scope_version: int) -> LeaseLimit:
        key = CacheKey(self.name, scope)
        cached = self.cache.get(key)
        if cached is not None:
            return cached
        value = self.backend.fetch(scope, scope_version)
        lease = LeaseLimit(scope=scope, scope_version=scope_version,
                           max_parallel=value, reason="backend")
        self.cache.put(key, lease)
        return lease
