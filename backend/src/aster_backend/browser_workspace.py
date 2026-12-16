"""Short-lived, user-owned screenshots for the live browser workspace."""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from queue import Empty, Full, Queue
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


@dataclass
class BrowserTakeoverSession:
    user_id: str
    task_id: str
    expires_at: float
    mode: str = "agent"
    reason: str | None = None
    private_frame: bytes | None = None
    commands: Queue = field(default_factory=Queue)


class BrowserTakeoverStore:
    """Process-local handoff queue; Playwright is only touched by its owner thread."""

    def __init__(self, *, ttl_seconds: int = 600, max_sessions: int = 32) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_sessions = max_sessions
        self._sessions: dict[str, BrowserTakeoverSession] = {}
        self._lock = threading.RLock()

    def register(self, user_id: str, task_id: str) -> BrowserTakeoverSession:
        with self._lock:
            self._expire_locked()
            if len(self._sessions) >= self.max_sessions:
                raise RuntimeError("browser_session_limit")
            item = BrowserTakeoverSession(
                user_id=user_id,
                task_id=task_id,
                expires_at=time.monotonic() + self.ttl_seconds,
                commands=Queue(maxsize=32),
            )
            self._sessions[task_id] = item
            return item

    def unregister(self, user_id: str, task_id: str) -> None:
        with self._lock:
            item = self._sessions.get(task_id)
            if item and item.user_id == user_id:
                self._clear_sensitive_state(item)
                item.mode = "closed"
                self._sessions.pop(task_id, None)

    def require_intervention(self, user_id: str, task_id: str, reason: str) -> None:
        with self._lock:
            item = self._owned_locked(user_id, task_id)
            item.mode = "takeover_required"
            item.reason = reason
            item.expires_at = time.monotonic() + self.ttl_seconds
            item.private_frame = None

    def take_control(self, user_id: str, task_id: str) -> str:
        with self._lock:
            item = self._owned_locked(user_id, task_id)
            if item.mode != "takeover_required":
                raise ValueError("browser_takeover_not_required")
            item.mode = "human"
            item.expires_at = time.monotonic() + self.ttl_seconds
            return item.reason or "user_intervention_required"

    def submit_input(self, user_id: str, task_id: str, command: dict) -> None:
        with self._lock:
            item = self._owned_locked(user_id, task_id)
            if item.mode != "human":
                raise ValueError("browser_user_control_required")
            try:
                item.commands.put_nowait(dict(command))
            except Full as exc:
                raise ValueError("browser_input_queue_full") from exc
            item.expires_at = time.monotonic() + self.ttl_seconds

    def use_saved_session(self, user_id: str, task_id: str, storage_state: dict) -> None:
        self.submit_input(
            user_id,
            task_id,
            {"action": "restore_session", "storage_state": storage_state},
        )

    def resume(self, user_id: str, task_id: str, *, save_session: bool) -> None:
        with self._lock:
            item = self._owned_locked(user_id, task_id)
            if item.mode != "human":
                raise ValueError("browser_user_control_required")
            item.mode = "resume_requested"
            try:
                item.commands.put_nowait({"action": "resume", "save_session": save_session})
            except Full as exc:
                item.mode = "human"
                raise ValueError("browser_input_queue_full") from exc

    def complete_resume(self, user_id: str, task_id: str) -> None:
        with self._lock:
            item = self._owned_locked(user_id, task_id)
            item.mode = "agent"
            item.reason = None
            item.private_frame = None

    def refresh_private_view(self, user_id: str, task_id: str) -> None:
        with self._lock:
            item = self._owned_locked(user_id, task_id)
            item.mode = "human"
            item.expires_at = time.monotonic() + self.ttl_seconds

    def request_stop(self, user_id: str, task_id: str) -> None:
        with self._lock:
            item = self._owned_locked(user_id, task_id)
            item.mode = "stop_requested"
            self._clear_pending_commands(item)

    def next_command(self, user_id: str, task_id: str) -> dict | None:
        with self._lock:
            item = self._owned_locked(user_id, task_id)
            try:
                return item.commands.get_nowait()
            except Empty:
                return None

    def state(self, user_id: str, task_id: str) -> dict:
        with self._lock:
            item = self._owned_locked(user_id, task_id)
            return {"mode": item.mode, "reason": item.reason}

    def set_private_frame(self, user_id: str, task_id: str, content: bytes) -> None:
        if not content or len(content) > 400_000:
            raise ValueError("browser_private_frame_size_invalid")
        with self._lock:
            item = self._owned_locked(user_id, task_id)
            if item.mode == "human":
                item.private_frame = content

    def private_frame(self, user_id: str, task_id: str) -> bytes | None:
        with self._lock:
            item = self._owned_locked(user_id, task_id)
            return item.private_frame if item.mode == "human" else None

    def _owned_locked(self, user_id: str, task_id: str) -> BrowserTakeoverSession:
        candidate = self._sessions.get(task_id)
        if candidate and candidate.user_id == user_id and candidate.expires_at <= time.monotonic():
            self._clear_sensitive_state(candidate)
            candidate.mode = "expired"
            self._sessions.pop(task_id, None)
            raise KeyError("browser_session_expired")
        self._expire_locked()
        item = self._sessions.get(task_id)
        if item is None or item.user_id != user_id:
            raise KeyError("browser_session_not_found")
        if item.expires_at <= time.monotonic():
            self._clear_sensitive_state(item)
            self._sessions.pop(task_id, None)
            raise KeyError("browser_session_expired")
        return item

    @staticmethod
    def _clear_pending_commands(item: BrowserTakeoverSession) -> None:
        while True:
            try:
                command = item.commands.get_nowait()
            except Empty:
                return
            if isinstance(command, dict):
                command.clear()

    @classmethod
    def _clear_sensitive_state(cls, item: BrowserTakeoverSession) -> None:
        item.private_frame = None
        cls._clear_pending_commands(item)

    def _expire_locked(self) -> None:
        now = time.monotonic()
        expired = [task_id for task_id, item in self._sessions.items() if item.expires_at <= now]
        for task_id in expired:
            item = self._sessions[task_id]
            self._clear_sensitive_state(item)
            item.mode = "expired"
            self._sessions.pop(task_id, None)
