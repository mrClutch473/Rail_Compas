"""Shared cache for page data. Pages put what their data depends on into the key
(for prices: when each seller was last synced), so new prices are seen at once."""

from collections.abc import Callable
from datetime import datetime

from django.core.cache import cache
from django.utils import timezone


def _key(name: str, parts) -> str:
    return ":".join(str(p) for p in (name, *parts))


def cached[T](name: str, *parts, build: Callable[[], T], ttl: int = 600) -> T:
    value = cache.get(_key(name, parts))
    if value is None:
        value = refresh(name, *parts, build=build, ttl=ttl)
    return value


def refresh[T](name: str, *parts, build: Callable[[], T], ttl: int = 600) -> T:
    value = build()
    cache.set(_key(name, parts), value, ttl)
    return value


HEARTBEAT_KEY = "worker-heartbeat"


def beat() -> None:
    cache.set(HEARTBEAT_KEY, timezone.now().isoformat(), None)


def worker_heartbeat() -> datetime | None:
    raw = cache.get(HEARTBEAT_KEY)
    return datetime.fromisoformat(raw) if raw else None
