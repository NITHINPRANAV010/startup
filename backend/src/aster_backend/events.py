import asyncio
import queue
import secrets
import threading
import time
from collections import defaultdict

from aster_backend.models import TaskEventRecord


class EventBroker:
    """Single-process event fan-out; events are also persisted in SQL for recovery."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: dict[str, set[queue.Queue[TaskEventRecord]]] = defaultdict(set)
        self._tickets: dict[str, tuple[str, str, float]] = {}

    def publish(self, event: TaskEventRecord) -> None:
        with self._lock:
            subscribers = tuple(self._subscribers.get(event.task_id, ()))
        for subscriber in subscribers:
            try:
                subscriber.put_nowait(event)
            except queue.Full:
                pass

    def subscribe(self, task_id: str) -> queue.Queue[TaskEventRecord]:
        subscriber: queue.Queue[TaskEventRecord] = queue.Queue(maxsize=500)
        with self._lock:
            self._subscribers[task_id].add(subscriber)
        return subscriber

    def unsubscribe(self, task_id: str, subscriber: queue.Queue[TaskEventRecord]) -> None:
        with self._lock:
            self._subscribers[task_id].discard(subscriber)

    def issue_ticket(self, user_id: str, task_id: str) -> str:
        ticket = secrets.token_urlsafe(32)
        with self._lock:
            self._tickets[ticket] = (user_id, task_id, time.monotonic() + 60)
        return ticket

    def consume_ticket(self, ticket: str, user_id: str, task_id: str) -> bool:
        with self._lock:
            stored = self._tickets.pop(ticket, None)
        return bool(
            stored
            and stored[0] == user_id
            and stored[1] == task_id
            and stored[2] >= time.monotonic()
        )

    def consume_ticket_for_task(self, ticket: str, task_id: str) -> str | None:
        with self._lock:
            stored = self._tickets.pop(ticket, None)
        if not stored or stored[1] != task_id or stored[2] < time.monotonic():
            return None
        return stored[0]


broker = EventBroker()


def event_to_json(event: TaskEventRecord) -> dict:
    return {
        "event_id": event.id,
        "task_id": event.task_id,
        "sequence": event.sequence,
        "occurred_at": event.occurred_at.isoformat(),
        "type": event.event_type,
        "data": event.data,
    }


async def next_event(subscriber: queue.Queue[TaskEventRecord]) -> TaskEventRecord | None:
    try:
        return await asyncio.to_thread(subscriber.get, True, 15)
    except queue.Empty:
        return None
