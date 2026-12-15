"""Short-lived, user-owned screenshots for the live browser workspace."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from uuid import uuid4


@dataclass(frozen=True)
class BrowserScreenshot:
    user_id: str
    task_id: str
    content: bytes
    created_at: float


class BrowserScreenshotStore:
    """Keep redacted frames in bounded process memory; never persist image bytes."""

    def __init__(
        self,
        *,
        ttl_seconds: int = 900,
        max_total_bytes: int = 32 * 1024 * 1024,
        max_image_bytes: int = 400 * 1024,
    ) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_total_bytes = max_total_bytes
        self.max_image_bytes = max_image_bytes
        self._entries: OrderedDict[str, BrowserScreenshot] = OrderedDict()
        self._total_bytes = 0
        self._lock = threading.Lock()

    def put(self, user_id: str, task_id: str, content: bytes) -> str:
        if not content or len(content) > self.max_image_bytes:
            raise ValueError("browser_screenshot_size_invalid")
        with self._lock:
            self._expire_locked()
            screenshot_id = str(uuid4())
            self._entries[screenshot_id] = BrowserScreenshot(
                user_id=user_id,
                task_id=task_id,
                content=content,
                created_at=time.monotonic(),
            )
            self._total_bytes += len(content)
            while self._total_bytes > self.max_total_bytes and self._entries:
                _, oldest = self._entries.popitem(last=False)
                self._total_bytes -= len(oldest.content)
            return screenshot_id

    def get(self, user_id: str, task_id: str, screenshot_id: str) -> bytes | None:
        with self._lock:
            self._expire_locked()
            entry = self._entries.get(screenshot_id)
            if entry is None or (entry.user_id, entry.task_id) != (user_id, task_id):
                return None
            self._entries.move_to_end(screenshot_id)
            return entry.content

    def delete_task(self, user_id: str, task_id: str) -> None:
        with self._lock:
            stale = [
                key
                for key, entry in self._entries.items()
                if (entry.user_id, entry.task_id) == (user_id, task_id)
            ]
            for key in stale:
                self._total_bytes -= len(self._entries.pop(key).content)

    def _expire_locked(self) -> None:
        cutoff = time.monotonic() - self.ttl_seconds
        expired = [key for key, entry in self._entries.items() if entry.created_at < cutoff]
        for key in expired:
            self._total_bytes -= len(self._entries.pop(key).content)
