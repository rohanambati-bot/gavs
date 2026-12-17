"""In-process pub/sub for Server-Sent Events.

Writes happen in worker threads; subscribers are asyncio queues on the server's event loop.
publish() is thread-safe. A single backend instance is enough for the prototype; with several
instances, swap this for Postgres LISTEN/NOTIFY behind the same publish/subscribe interface.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
from collections.abc import AsyncIterator
from dataclasses import dataclass, field


@dataclass(eq=False)
class _Subscriber:
    topics: frozenset[str]
    queue: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=256))
    loop: asyncio.AbstractEventLoop | None = None


class Hub:
    def __init__(self) -> None:
        self._subs: set[_Subscriber] = set()
        self._lock = threading.Lock()

    def publish(self, topic: str, message: dict) -> None:
        with self._lock:
            targets = [s for s in self._subs if topic in s.topics]
        for sub in targets:
            if sub.loop is None or sub.loop.is_closed():
                continue
            sub.loop.call_soon_threadsafe(_offer, sub.queue, {"topic": topic, **message})

    @contextlib.asynccontextmanager
    async def subscribe(self, *topics: str) -> AsyncIterator[asyncio.Queue]:
        sub = _Subscriber(frozenset(topics), loop=asyncio.get_running_loop())
        with self._lock:
            self._subs.add(sub)
        try:
            yield sub.queue
        finally:
            with self._lock:
                self._subs.discard(sub)

    def listening(self, topic: str) -> bool:
        with self._lock:
            return any(topic in s.topics for s in self._subs)

    @property
    def subscriber_count(self) -> int:
        with self._lock:
            return len(self._subs)


def _offer(queue: asyncio.Queue, message: dict) -> None:
    if queue.full():  # a slow client loses the oldest update, never blocks a writer
        with contextlib.suppress(asyncio.QueueEmpty):
            queue.get_nowait()
    queue.put_nowait(message)


def shop_topic(shop_id: str) -> str:
    return f"shop:{shop_id}"


def job_topic(job_id: str) -> str:
    return f"job:{job_id}"


def karigar_topic(karigar_id: str) -> str:
    return f"karigar:{karigar_id}"


def call_topic(call_id: str) -> str:
    return f"call:{call_id}"
