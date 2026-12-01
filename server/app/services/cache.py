"""Key/value cache: Redis when REDIS_URL is set, otherwise an in-process dict.

Rules (brief §9.4):
- Values are JSON. Keys are built with `make_key`, which hashes long parts.
- Cache failures never break a request: errors are logged and treated as a miss.
- Never cache anything that mixes users or any answer evaluation.
"""

import hashlib
import json
import logging
import time
from typing import Any

from redis.asyncio import Redis

from app.config import get_settings

log = logging.getLogger(__name__)

_memory: dict[str, tuple[float | None, str]] = {}  # key -> (expires_at, json)
_redis: Redis | None = None
stats = {"hits": 0, "misses": 0}


def _client() -> Redis | None:
    global _redis
    url = get_settings().redis_url
    if not url:
        return None
    if _redis is None:
        _redis = Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2)
    return _redis


def make_key(prefix: str, *parts: object) -> str:
    """`make_key("ret", 3, query, filters)` -> `ret:3:<sha256 of the rest>`.

    The first part is kept readable (e.g. a version or model name) so keys can be
    inspected; everything after it is hashed so keys stay short and contain no user text.
    """
    if not parts:
        return prefix
    head, *rest = parts
    if not rest:
        return f"{prefix}:{head}"
    digest = hashlib.sha256(json.dumps(rest, sort_keys=True, default=str).encode()).hexdigest()
    return f"{prefix}:{head}:{digest}"


async def get(key: str) -> Any | None:
    try:
        client = _client()
        if client is not None:
            raw = await client.get(key)
        else:
            raw = _memory_get(key)
    except Exception:  # fail open
        log.warning("cache get failed", extra={"fields": {"key_prefix": key.split(":")[0]}})
        raw = None
    if raw is None:
        stats["misses"] += 1
        return None
    stats["hits"] += 1
    return json.loads(raw)


async def set(key: str, value: Any, ttl_seconds: int | None = None) -> None:
    raw = json.dumps(value, default=str)
    try:
        client = _client()
        if client is not None:
            await client.set(key, raw, ex=ttl_seconds)
        else:
            expires = time.monotonic() + ttl_seconds if ttl_seconds else None
            _memory[key] = (expires, raw)
    except Exception:
        log.warning("cache set failed", extra={"fields": {"key_prefix": key.split(":")[0]}})


async def delete(key: str) -> None:
    try:
        client = _client()
        if client is not None:
            await client.delete(key)
        else:
            _memory.pop(key, None)
    except Exception:
        log.warning("cache delete failed", extra={"fields": {"key_prefix": key.split(":")[0]}})


async def ping() -> bool:
    """Used by /ready. True when Redis answers (or when no Redis is configured)."""
    client = _client()
    if client is None:
        return True
    try:
        return bool(await client.ping())
    except Exception:
        return False


def clear_memory() -> None:
    """Tests only: reset the in-process cache and counters."""
    _memory.clear()
    stats.update(hits=0, misses=0)


def _memory_get(key: str) -> str | None:
    item = _memory.get(key)
    if item is None:
        return None
    expires, raw = item
    if expires is not None and expires <= time.monotonic():
        _memory.pop(key, None)
        return None
    return raw
