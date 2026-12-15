"""Broker in-memory per gli eventi live (Server-Sent Events) verso la dashboard."""
import asyncio


class Broker:
    def __init__(self) -> None:
        self.clients: set[asyncio.Queue] = set()

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self.clients.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        self.clients.discard(q)

    def publish(self, event: str, data: dict) -> None:
        for q in list(self.clients):
            try:
                q.put_nowait((event, data))
            except asyncio.QueueFull:  # client lento: scarta, non blocca gli altri
                pass


broker = Broker()
