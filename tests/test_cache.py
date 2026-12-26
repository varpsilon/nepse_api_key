import asyncio
import pytest
from app.cache import Cache


@pytest.mark.asyncio
async def test_cache_fresh_hit_and_miss():
    c = Cache()
    calls = 0

    async def f():
        nonlocal calls
        calls += 1
        return {"n": calls}

    a = await c.get("k", f, ttl=60)
    b = await c.get("k", f, ttl=60)
    assert a == b == {"n": 1}
    assert calls == 1


@pytest.mark.asyncio
async def test_cache_single_flight():
    c = Cache()
    calls = 0

    async def f():
        nonlocal calls
        calls += 1
        await asyncio.sleep(0.05)
        return calls

    res = await asyncio.gather(*[c.get("k", f, ttl=60) for _ in range(5)])
    assert res == [1, 1, 1, 1, 1]
    assert calls == 1


@pytest.mark.asyncio
async def test_cache_stale_fallback_on_error():
    c = Cache()
    c.put("k", "old", ttl=0)  # already stale

    async def boom():
        raise RuntimeError("upstream down")

    assert await c.get("k", boom, ttl=60) == "old"


@pytest.mark.asyncio
async def test_cache_bounded_lru_eviction():
    c = Cache(max_entries=3)
    for i in range(4):
        c.put(f"k{i}", i, ttl=60)
    # k0 was least recently used and got evicted; k1..k3 remain
    assert c.get_stale("k0") is None
    assert c.get_stale("k3") == 3
    # a hit refreshes recency: touching k1 makes k2 the next eviction target
    async def f():
        return 1
    assert await c.get("k1", f, ttl=60, now=1.0) == 1
    c.put("k4", 4, ttl=60)
    assert c.get_stale("k2") is None
    assert c.get_stale("k1") == 1
    assert c.stats()["entries"] == 3


@pytest.mark.asyncio
async def test_cache_raises_without_stale():
    c = Cache()

    async def boom():
        raise RuntimeError("upstream down")

    with pytest.raises(RuntimeError):
        await c.get("missing", boom, ttl=60)
