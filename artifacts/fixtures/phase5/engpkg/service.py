"""Service wrapper used by tests and docs."""
from .router import Backend, LeaseRouter


def default_router() -> LeaseRouter:
    backend = Backend({("tenant-a", 1): 4, ("tenant-a", 2): 8,
                       ("tenant-b", 1): 2, ("tenant-b", 2): 3})
    return LeaseRouter("primary", backend)


def describe_limits(router: LeaseRouter, scope: str, versions):
    out = []
    for v in versions:
        lease = router.resolve_limit(scope, v)
        out.append(lease.describe())
    return out
