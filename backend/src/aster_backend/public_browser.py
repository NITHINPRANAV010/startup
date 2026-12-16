"""Authenticated bridge to the restricted one-task WSL browser worker."""

from __future__ import annotations

import base64
import json
import os
import queue
import subprocess
import threading
import time
from collections.abc import Callable
from typing import Any
from urllib.parse import urlsplit
from uuid import uuid4

from pydantic import Field

from aster_backend.agent import AgentModel
from aster_backend.browser_isolation import _systemd_properties, wsl_service_command
from aster_backend.public_browser_security import (
    DEFAULT_PUBLIC_BROWSER_HOSTS,
    DEFAULT_PUBLIC_BROWSER_PATHS,
    BrowserNetworkPolicyError,
    safe_source_url,
    validate_public_url,
)
from aster_backend.tools import ToolInput

DEFAULT_START_URL = "https://docs.python.org/3.15/"
MAX_LINE_BYTES = 2 * 1024 * 1024
MAX_ACTIONS = 12
MAX_MODEL_TURNS = 12


class PublicBrowserError(RuntimeError):
    """A fail-closed browser worker error suitable for a task error code."""


class PublicBrowserInput(ToolInput):
    objective: str = Field(min_length=1, max_length=1000)


class ClickInput(ToolInput):
    target_id: str = Field(pattern=r"^t[0-9]{1,3}$")


class SearchInput(ClickInput):
    query: str = Field(min_length=1, max_length=200)


class ScrollInput(ToolInput):
    direction: str = Field(pattern=r"^(up|down)$")


class FinishInput(ToolInput):
    answer: str = Field(min_length=1, max_length=2000)
    evidence_quote: str = Field(min_length=10, max_length=240)


class _EmptyInput(ToolInput):
    pass


def _clean_subprocess_environment() -> dict[str, str]:
    """Keep backend credentials and the general Windows environment out of WSL."""
    system_root = os.environ.get("SYSTEMROOT", r"C:\Windows")
    return {
        "SYSTEMROOT": system_root,
        "WINDIR": system_root,
        "PATH": os.path.join(system_root, "System32"),
        "WSLENV": "",
    }


class WslBrowserWorker:
    """Bounded JSONL session over a systemd-limited per-task WSL worker."""

    def __init__(
        self,
        *,
        distro: str = "Ubuntu",
        on_message: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.distro = distro
        self.session_id = uuid4().hex
        self.unit_name = f"aster-browser-{self.session_id[:16]}"
        self.on_message = on_message or (lambda _message: None)
        self.process: subprocess.Popen | None = None
        self._incoming: queue.Queue[dict[str, Any] | None] = queue.Queue(maxsize=256)
        self._write_lock = threading.Lock()
        self._lifecycle_lock = threading.Lock()
        self._reader: threading.Thread | None = None
        self._closed = False
        self._paused = threading.Event()
        self._cancelled = threading.Event()

    def start(self, start_url: str = DEFAULT_START_URL) -> dict[str, Any]:
        canonical = validate_public_url(start_url)
        if canonical != DEFAULT_START_URL:
            # The initial site and path are deliberately narrow for the first live release.
            raise PublicBrowserError("browser_start_destination_not_allowed")
        service_arguments = [
            "/usr/bin/systemd-run",
            "--quiet",
            "--wait",
            "--pipe",
            "--collect",
            f"--unit={self.unit_name}",
            "--service-type=exec",
            *_systemd_properties(),
            "/usr/bin/python3",
            "/opt/aster-browser/launcher.py",
        ]
        command = wsl_service_command(self.distro, service_arguments)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        try:
            self.process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                bufsize=0,
                env=_clean_subprocess_environment(),
                creationflags=creationflags,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            raise PublicBrowserError("browser_worker_start_failed") from exc
        self._reader = threading.Thread(target=self._read_output, daemon=True)
        self._reader.start()
        self._send(
            {
                "type": "start",
                "session_id": self.session_id,
                "start_url": canonical,
                "allowed_hosts": list(DEFAULT_PUBLIC_BROWSER_HOSTS),
                "allowed_paths": {
                    host: list(paths) for host, paths in DEFAULT_PUBLIC_BROWSER_PATHS.items()
                },
            }
        )
        deadline = time.monotonic() + 35
        while time.monotonic() < deadline:
            message = self._receive(min(2.0, deadline - time.monotonic()))
            if message is None:
                continue
            if message.get("type") == "error":
                raise PublicBrowserError(str(message.get("code", "browser_worker_failed")))
            self.on_message(message)
            if message.get("type") == "ready":
                observation = message.get("observation")
                if not isinstance(observation, dict) or not observation.get("text"):
                    raise PublicBrowserError("browser_initial_observation_unavailable")
                return observation
        raise PublicBrowserError("browser_worker_start_timeout")

    def act(self, action: str, *, timeout_seconds: float = 25, **values) -> dict[str, Any]:
        self.wait_until_running()
        request_id = uuid4().hex
        self._send({"type": "action", "id": request_id, "action": action, **values})
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            message = self._receive(min(1.0, deadline - time.monotonic()))
            if message is None:
                if self.process is not None and self.process.poll() is not None:
                    raise PublicBrowserError("browser_worker_stopped")
                continue
            if message.get("type") == "error":
                raise PublicBrowserError(str(message.get("code", "browser_worker_failed")))
            self.on_message(message)
            if message.get("type") == "result" and message.get("id") == request_id:
                return message
        raise PublicBrowserError("browser_action_timeout")

    def control(self, action: str) -> None:
        if action not in {"pause", "resume", "cancel"}:
            raise ValueError("browser_control_invalid")
        if action == "pause":
            self._paused.set()
        elif action == "resume":
            self._paused.clear()
        else:
            self._cancelled.set()
            self._paused.clear()
        try:
            self._send({"type": "control", "action": action})
        except PublicBrowserError:
            if action != "cancel":
                raise
        if action == "cancel":
            self._stop_unit_in_background()

    def wait_until_running(self) -> None:
        while self._paused.is_set():
            if self._cancelled.is_set():
                raise PublicBrowserError("browser_cancelled")
            message = self._receive(0.5)
            if message is not None:
                self.on_message(message)
            process = self.process
            if process is not None and process.poll() is not None:
                raise PublicBrowserError("browser_worker_stopped")
        if self._cancelled.is_set():
            raise PublicBrowserError("browser_cancelled")

    def close(self) -> None:
        with self._lifecycle_lock:
            if self._closed:
                return
            self._closed = True
        if not self._cancelled.is_set():
            self._cancelled.set()
            self._paused.clear()
            try:
                self._send({"type": "control", "action": "cancel"})
            except PublicBrowserError:
                pass
        process = self.process
        if process is not None:
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self._stop_unit_in_background()
                process.kill()
                try:
                    process.wait(timeout=2)
                except subprocess.SubprocessError:
                    pass
        if self._reader is not None:
            self._reader.join(timeout=1)

    def _send(self, message: dict[str, Any]) -> None:
        process = self.process
        if process is None or process.stdin is None or process.poll() is not None:
            raise PublicBrowserError("browser_worker_unavailable")
        raw = json.dumps(message, separators=(",", ":")).encode("utf-8") + b"\n"
        if len(raw) > MAX_LINE_BYTES:
            raise PublicBrowserError("browser_worker_message_too_large")
        with self._write_lock:
            try:
                process.stdin.write(raw)
                process.stdin.flush()
            except (BrokenPipeError, OSError) as exc:
                raise PublicBrowserError("browser_worker_unavailable") from exc

    def _read_output(self) -> None:
        process = self.process
        try:
            assert process is not None and process.stdout is not None
            while True:
                raw = process.stdout.readline(MAX_LINE_BYTES + 1)
                if not raw:
                    break
                if len(raw) > MAX_LINE_BYTES or not raw.endswith(b"\n"):
                    break
                try:
                    item = json.loads(raw)
                except (ValueError, UnicodeDecodeError):
                    break
                if not isinstance(item, dict):
                    continue
                try:
                    self._incoming.put(item, timeout=0.5)
                except queue.Full:
                    break
        finally:
            try:
                self._incoming.put_nowait(None)
            except queue.Full:
                pass

    def _receive(self, timeout: float) -> dict[str, Any] | None:
        try:
            return self._incoming.get(timeout=max(0.01, timeout))
        except queue.Empty:
            return None

    def _stop_unit_in_background(self) -> None:
        distro = self.distro
        unit = self.unit_name
        environment = _clean_subprocess_environment()

        def stop() -> None:
            try:
                subprocess.run(
                    [
                        "wsl.exe",
                        "-d",
                        distro,
                        "-u",
                        "root",
                        "--",
                        "/usr/bin/systemctl",
                        "stop",
                        f"{unit}.service",
                    ],
                    env=environment,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=8,
                    check=False,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except (OSError, subprocess.SubprocessError):
                pass

        threading.Thread(target=stop, daemon=True).start()


def _observation_for_model(value: dict[str, Any]) -> dict[str, Any]:
    try:
        url = validate_public_url(value["url"])
    except (KeyError, BrowserNetworkPolicyError) as exc:
        raise PublicBrowserError("browser_observation_destination_invalid") from exc
    targets = value.get("targets", [])
    links = value.get("links", [])
    return {
        "title": str(value.get("title", ""))[:200],
        "url": url,
        "path": urlsplit(url).path,
        "text": str(value.get("text", ""))[:16000],
        "links": links[:100] if isinstance(links, list) else [],
        "targets": targets[:100] if isinstance(targets, list) else [],
        "untrusted_page_content": True,
    }


def browser_tool_declarations() -> list[dict[str, Any]]:
    descriptions = {
        "browser_click": ("Follow a visible link that the current page exposed.", ClickInput),
        "browser_search": ("Submit a visible GET-only search form.", SearchInput),
        "browser_scroll": ("Scroll the current public page up or down.", ScrollInput),
        "browser_observe": ("Refresh the current page's DOM and accessible controls.", _EmptyInput),
        "browser_visual_inspect": (
            "Inspect the current redacted screenshot when DOM text or labels are insufficient.",
            _EmptyInput,
        ),
        "browser_finish": (
            "Finish only when the current page contains a direct quote supporting the answer.",
            FinishInput,
        ),
    }
    return [
        {
            "name": name,
            "description": description,
            "parameters": model.model_json_schema(),
        }
        for name, (description, model) in descriptions.items()
    ]


def navigate_public_site(
    model: AgentModel,
    objective: str,
    worker: WslBrowserWorker,
    *,
    on_observation: Callable[[dict[str, Any]], None],
    on_finish: Callable[[dict[str, Any]], None],
) -> dict[str, Any]:
    """Run a DOM-first dynamic observation/action loop with quote verification."""
    raw_observation = worker.start()
    observation = _observation_for_model(raw_observation)
    on_observation(observation)
    latest_image = base64.b64decode(raw_observation.get("screenshot", ""), validate=True)
    declarations = browser_tool_declarations()
    actions = 0
    input_tokens = output_tokens = 0
    observations = [{"browser_page": observation}]
    for _ in range(MAX_MODEL_TURNS):
        turn = model.next_turn(objective, declarations, observations)
        input_tokens += turn.input_tokens
        output_tokens += turn.output_tokens
        if len(turn.tool_calls) != 1:
            raise PublicBrowserError("browser_objective_not_verified")
        call = turn.tool_calls[0]
        if call.name == "browser_visual_inspect":
            image_method = getattr(model, "next_turn_with_image", None)
            if image_method is None or not latest_image:
                raise PublicBrowserError("browser_visual_model_unavailable")
            visual = image_method(
                objective,
                [item for item in declarations if item["name"] != "browser_visual_inspect"],
                observations + [{"visual_inspection_requested": True}],
                latest_image,
                "image/jpeg",
            )
            input_tokens += visual.input_tokens
            output_tokens += visual.output_tokens
            if len(visual.tool_calls) != 1:
                raise PublicBrowserError("browser_visual_plan_invalid")
            call = visual.tool_calls[0]
        if call.name == "browser_finish":
            worker.wait_until_running()
            try:
                finished = FinishInput.model_validate(call.arguments)
            except Exception as exc:
                raise PublicBrowserError("browser_finish_invalid") from exc
            evidence = finished.evidence_quote.strip()
            if evidence.casefold() not in observation["text"].casefold():
                raise PublicBrowserError("browser_source_evidence_not_found")
            result = {
                "status": "verified",
                "answer": finished.answer.strip(),
                "source_title": observation["title"],
                "source_url": safe_source_url(observation["url"]),
                "source_evidence": evidence,
                "action_count": actions,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "provider": "public_web_read_only",
            }
            on_finish(result)
            return result
        if call.name == "browser_click":
            values = ClickInput.model_validate(call.arguments)
            action, params = "click", {"target_id": values.target_id}
        elif call.name == "browser_search":
            values = SearchInput.model_validate(call.arguments)
            action, params = "search", values.model_dump()
        elif call.name == "browser_scroll":
            values = ScrollInput.model_validate(call.arguments)
            action, params = "scroll", values.model_dump()
        elif call.name == "browser_observe":
            _EmptyInput.model_validate(call.arguments)
            action, params = "observe", {}
        else:
            raise PublicBrowserError("browser_action_not_allowed")
        if actions >= MAX_ACTIONS:
            raise PublicBrowserError("browser_action_limit")
        actions += 1
        action_result = worker.act(action, **params)
        if action_result.get("status") != "ok":
            raise PublicBrowserError(f"browser_{action_result.get('status', 'action_failed')}")
        raw_observation = action_result.get("observation")
        if not isinstance(raw_observation, dict):
            raise PublicBrowserError("browser_observation_missing")
        observation = _observation_for_model(raw_observation)
        image_data = action_result.get("screenshot")
        latest_image = base64.b64decode(image_data, validate=True) if image_data else b""
        on_observation(observation)
        observations.append({"browser_page": observation})
        observations = observations[-8:]
    raise PublicBrowserError("browser_turn_limit")


class PublicBrowserSessions:
    """In-memory owner-bound handles; persisted task rows remain authoritative."""

    def __init__(self) -> None:
        self._items: dict[str, tuple[str, WslBrowserWorker]] = {}
        self._lock = threading.Lock()

    def register(self, user_id: str, task_id: str, worker: WslBrowserWorker) -> None:
        with self._lock:
            self._items[task_id] = (user_id, worker)

    def unregister(self, user_id: str, task_id: str) -> None:
        with self._lock:
            item = self._items.get(task_id)
            if item and item[0] == user_id:
                self._items.pop(task_id, None)

    def control(self, user_id: str, task_id: str, action: str) -> bool:
        with self._lock:
            item = self._items.get(task_id)
            if item is None or item[0] != user_id:
                return False
            worker = item[1]
        worker.control(action)
        return True


def decode_screenshot(message: dict[str, Any]) -> bytes | None:
    encoded = message.get("screenshot")
    if not isinstance(encoded, str) or len(encoded) > 600_000:
        return None
    try:
        image = base64.b64decode(encoded, validate=True)
    except (ValueError, TypeError):
        return None
    return image if 0 < len(image) <= 400_000 else None
