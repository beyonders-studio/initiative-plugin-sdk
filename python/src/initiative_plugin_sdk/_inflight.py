"""One piece of work for every caller that asks for it at the same time."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine, Hashable
from typing import Any


def share[K: Hashable, T](
    inflight: dict[K, asyncio.Task[T]], key: K, work: Callable[[], Coroutine[Any, Any, T]]
) -> asyncio.Future[T]:
    """What ``work`` answers for ``key``: the work under way, or a new one. It
    runs in a task of its own, so a caller cancelled while it waits leaves it
    running for the others."""
    task = inflight.get(key)
    if task is None:
        task = inflight[key] = asyncio.create_task(work())

        def done(finished: asyncio.Task[T]) -> None:
            del inflight[key]
            # Retrieved here, so a failure whose callers have all gone logs nothing.
            if not finished.cancelled():
                finished.exception()

        task.add_done_callback(done)
    return asyncio.shield(task)
