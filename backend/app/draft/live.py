"""In-process change notifications for drafts (one app process serves a draft)."""

import asyncio
import uuid
from collections import defaultdict


class Broadcaster:
    def __init__(self) -> None:
        self._listeners: defaultdict[uuid.UUID, set[asyncio.Queue[int]]] = defaultdict(set)

    def subscribe(self, draft_id: uuid.UUID) -> asyncio.Queue[int]:
        queue: asyncio.Queue[int] = asyncio.Queue(maxsize=16)
        self._listeners[draft_id].add(queue)
        return queue

    def unsubscribe(self, draft_id: uuid.UUID, queue: asyncio.Queue[int]) -> None:
        listeners = self._listeners.get(draft_id)
        if listeners is not None:
            listeners.discard(queue)
            if not listeners:
                del self._listeners[draft_id]

    def publish(self, draft_id: uuid.UUID, version: int) -> None:
        for queue in list(self._listeners.get(draft_id, ())):
            if queue.full():
                queue.get_nowait()
            queue.put_nowait(version)


broadcaster = Broadcaster()
