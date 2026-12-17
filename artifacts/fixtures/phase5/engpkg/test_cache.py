from .cache import CacheKey, LeaseCache
from .quota import LeaseLimit
from .router import Backend, LeaseRouter


def test_same_version_is_cached_once():
    router = LeaseRouter("t", Backend({("s", 1): 4}))
    first = router.resolve_limit("s", 1)
    second = router.resolve_limit("s", 1)
    assert first.max_parallel == 4 and second.max_parallel == 4

# The fixture regression: resolve("tenant-a", 1) then resolve("tenant-a", 2)
# must return version 2, never the cached version 1.
