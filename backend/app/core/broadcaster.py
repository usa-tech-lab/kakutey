import asyncio
import json
from datetime import datetime, timezone
from typing import AsyncGenerator


class Broadcaster:
    def __init__(self):
        self._queues: list[asyncio.Queue] = []

    async def publish(self, event_type: str, data: dict | None = None):
        msg = json.dumps({
            "type": event_type,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "data": data or {},
        })
        for q in list(self._queues):
            try:
                q.put_nowait(msg)
            except asyncio.QueueFull:
                pass

    async def subscribe(self) -> AsyncGenerator[str, None]:
        q: asyncio.Queue = asyncio.Queue(maxsize=64)
        self._queues.append(q)
        try:
            while True:
                msg = await q.get()
                yield msg
        finally:
            self._queues.remove(q)


broadcaster = Broadcaster()
