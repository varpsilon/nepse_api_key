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
async def test_cache_raises_without_stale():
    c = Cache()

    async def boom():
        raise RuntimeError("upstream down")

    with pytest.raises(RuntimeError):
        await c.get("missing", boom, ttl=60)
