"""In-memory response cache with single-flight refresh and stale fallback."""
from __future__ import annotations

import asyncio
import time
from typing import Any, Awaitable, Callable


class CacheEntry:
    __slots__ = ("value", "fresh_until", "stored_at")

    def __init__(self, value: Any, fresh_until: float, stored_at: float):
        self.value = value
        self.fresh_until = fresh_until
        self.stored_at = stored_at


class Cache:
    def __init__(self):
        self._entries: dict[str, CacheEntry] = {}
        self._locks: dict[str, asyncio.Lock] = {}
        self.hits = 0
        self.misses = 0

    def _lock_for(self, key: str) -> asyncio.Lock:
        lock = self._locks.get(key)
        if lock is None:
            lock = self._locks[key] = asyncio.Lock()
        return lock

    def get_stale(self, key: str):
        e = self._entries.get(key)
        if e is None:
            return None
        return e.value

    def put(self, key: str, value: Any, ttl: float, now: float | None = None):
        now = now or time.time()
        self._entries[key] = CacheEntry(value, now + ttl, now)

    def delete(self, key: str):
        self._entries.pop(key, None)

    def clear(self):
        self._entries.clear()

    def stats(self) -> dict:
        return {"entries": len(self._entries), "hits": self.hits, "misses": self.misses}

    async def get(
        self,
        key: str,
        fetcher: Callable[[], Awaitable[Any]],
        ttl: float,
        *,
        now: float | None = None,
    ) -> Any:
        now = now or time.time()
        entry = self._entries.get(key)
        if entry is not None and entry.fresh_until > now:
            self.hits += 1
            return entry.value

        lock = self._lock_for(key)
        async with lock:
            now = now or time.time()
            entry = self._entries.get(key)
            if entry is not None and entry.fresh_until > now:
                self.hits += 1
                return entry.value
            try:
                value = await fetcher()
            except Exception:
                stale = self._entries.get(key)
                if stale is not None:
                    # Keep serving stale data if the upstream fails.
                    self.misses += 1
                    return stale.value
                raise
            self._entries[key] = CacheEntry(value, now + ttl, now)
            self.misses += 1
            return value


_cache = Cache()


def get_cache() -> Cache:
    return _cache
