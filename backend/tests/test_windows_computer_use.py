import hashlib
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool

from aster_backend.agent import ModelTurn, ProposedToolCall
from aster_backend.auth import Actor
from aster_backend.config import Settings
from aster_backend.main import create_app
from aster_backend.models import ComputerUseSessionRecord, TaskEventRecord
from aster_backend.tools import ToolContext
from aster_backend.windows_computer_use import (
    NOTEPAD_AUMID,
    ComputerUseError,
    WindowsNotepadAdapter,
    _activate_packaged_notepad_process,
    _NotepadTarget,
)

TEST_TEXT = (
    "Aster is your personal AI assistant. It plans tasks, asks before important actions, "
    "and verifies what it does."
)
TARGET_ID = "t" * 43
DOCUMENT_ID = "d" * 32
WINDOW_TITLE = "Untitled - Notepad"


class ComputerUseTestModel:
    # A deterministic test planner stands in for Gemini function selection.
    mode = "live"

    def __init__(self):
        self.available_tool_sets = []

    def next_turn(self, command, tools, observations):
        names = {item["name"] for item in tools}
        self.available_tool_sets.append(names)
        launched = next(
            (item["result"] for item in observations if item["tool"] == "computer_open_notepad"),
            None,
        )
        observed = next(
            (item["result"] for item in observations if item["tool"] == "computer_observe_notepad"),
            None,
        )
        if launched is None:
            return ModelTurn(
                "I will open a new Notepad window for this draft.",
                [ProposedToolCall("computer_open_notepad", {"application": "notepad"})],
            )
        if observed is None:
            return ModelTurn(
                "I will inspect the new Notepad document before preparing the text.",
                [
                    ProposedToolCall(
                        "computer_observe_notepad",
                        {
                            "application": "notepad",
                            "target_id": launched["target_id"],
                            "document_id": launched["document_id"],
                        },
                    )
                ],
            )
        return ModelTurn(
            "Review this exact unsaved introduction before I enter it.",
            [
                ProposedToolCall(
                    "computer_prepare_notepad_text",
                    {
                        "application": "notepad",
                        "target_id": observed["target_id"],
                        "document_id": observed["document_id"],
                        "window_title": observed["window_title"],
                        "text": TEST_TEXT,
                    },
                )
            ],
        )


class FakeNotepadAdapter:
    control_active = False

    def __init__(self):
        self.opened = []
        self.typed = []
        self.emergency_stop = SimpleNamespace(is_stopped=True)

    def activate_control(self):
        self.control_active = True
        self.emergency_stop.is_stopped = False

    def deactivate_control(self):
        self.control_active = False
        self.emergency_stop.is_stopped = True

    def open_notepad(self, context, authorization_is_active):
        assert self.control_active
        assert authorization_is_active(context)
        self.opened.append(context)
        return {
            "provider": "windows_uia",
            "application": "Notepad",
            "target_id": TARGET_ID,
            "document_id": DOCUMENT_ID,
            "window_title": WINDOW_TITLE,
            "document_blank": True,
            "launched_by_aster": True,
            "control_types": ["Edit"],
            "simulated": False,
        }

    def observe_notepad(self, target_id, document_id, context):
        assert self.control_active
        assert target_id == TARGET_ID and document_id == DOCUMENT_ID
        return {
            "provider": "windows_uia",
            "application": "Notepad",
            "target_id": target_id,
            "document_id": document_id,
            "window_title": WINDOW_TITLE,
            "control_types": ["Edit"],
            "document_blank": True,
            "character_count": 0,
            "focused": True,
            "simulated": False,
        }

    def prepare_text(
        self,
        *,
        target_id,
        document_id,
        window_title,
        text,
        context,
        authorization_is_active,
    ):
        assert self.control_active
        assert authorization_is_active(context)
        assert (target_id, document_id, window_title) == (
            TARGET_ID,
            DOCUMENT_ID,
            WINDOW_TITLE,
        )
        self.typed.append(text)
        return {
            "provider": "windows_uia",
            "application": "Notepad",
            "target_id": target_id,
            "document_id": document_id,
            "window_title": window_title,
            "character_count": len(text),
            "content_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
            "verified": True,
            "saved": False,
            "emergency_stopped": False,
            "simulated": False,
        }


@pytest.fixture
def computer_api():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="sqlite://",
        llm_provider="mock",
        dev_auth_token="computer-use-test-token",
        dev_user_id="computer-user",
        enable_windows_computer_use=True,
    )
    model = ComputerUseTestModel()
    app = create_app(settings, database_engine=engine, agent_model=model)
    adapter = FakeNotepadAdapter()
    app.state.computer_use_adapter = adapter
    with TestClient(app) as client:
        yield client, app, adapter, model


@pytest.fixture
def computer_headers():
    return {"Authorization": "Bearer computer-use-test-token"}


def _connect(client, headers):
    return client.post(
        "/api/v1/integrations/computer-use/session",
        headers=headers,
        json={"application": "notepad", "duration_minutes": 15, "confirm_local_control": True},
    )


def _submit(client, headers):
    return client.post(
        "/api/v1/agent/commands",
        headers=headers,
        json={
            "command": "Open Notepad and write a short introduction about Aster. Let me review it.",
            "client_request_id": "notepad-introduction-0001",
        },
    )


def test_authenticated_computer_use_requires_connection_and_exact_approval(
    computer_api, computer_headers
):
    client, app, adapter, model = computer_api

    assert (
        client.get("/api/v1/integrations/computer-use/session", headers=computer_headers).json()[
            "active"
        ]
        is False
    )
    connected = _connect(client, computer_headers)
    assert connected.status_code == 200
    assert connected.json()["active"] is True
    assert set(connected.json()["granted_actions"]) == {
        "computer:launch",
        "computer:observe",
        "computer:type",
    }
    assert connected.json()["emergency_stop_hotkey"] == "Ctrl+Alt+F12"

    task_response = _submit(client, computer_headers)
    assert task_response.status_code == 200
    task = task_response.json()
    assert task["status"] == "waiting_for_approval"
    assert task["simulated"] is False
    assert task["selected_tools"] == [
        "computer_open_notepad",
        "computer_observe_notepad",
        "computer_prepare_notepad_text",
    ]
    assert adapter.opened and adapter.typed == []
    assert all("computer_prepare_notepad_text" in names for names in model.available_tool_sets)
    approval = task["approval"]
    assert approval["action"] == "computer_prepare_notepad_text"
    assert approval["parameters"]["text"] == TEST_TEXT
    assert approval["parameters"]["window_title"] == WINDOW_TITLE
    assert approval["parameters"]["target_id"] == TARGET_ID
    assert approval["parameters"]["document_id"] == DOCUMENT_ID

    response = client.post(
        f"/api/v1/approvals/{approval['approval_id']}/decision",
        headers=computer_headers,
        json={"decision": "approve", "idempotency_key": "approve-notepad-exact-text"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["result"]["verified"] is True
    assert response.json()["result"]["simulated"] is False
    assert response.json()["result"]["output"]["saved"] is False
    assert adapter.typed == [TEST_TEXT]


def test_tool_selection_and_execution_failure_are_persisted_for_the_user(
    computer_api, computer_headers
):
    client, app, adapter, model = computer_api
    assert _connect(client, computer_headers).status_code == 200

    def fail_to_find_window(_context, _authorization_is_active):
        raise ComputerUseError("computer_use_new_notepad_window_unavailable")

    adapter.open_notepad = fail_to_find_window
    response = _submit(client, computer_headers)
    assert response.status_code == 200
    task = response.json()
    assert task["status"] == "failed"
    assert task["error_code"] == "computer_use_new_notepad_window_unavailable"
    assert task["selected_tools"] == ["computer_open_notepad"]
    assert task["steps"][0]["title"] == "Computer Open Notepad"
    assert "computer_open_notepad" in model.available_tool_sets[0]

    with app.state.session_factory() as session:
        events = session.scalars(
            select(TaskEventRecord)
            .where(TaskEventRecord.task_id == task["task_id"])
            .order_by(TaskEventRecord.sequence)
        ).all()
    event_types = [event.event_type for event in events]
    assert "tool.selected" in event_types
    assert "task.executing" in event_types
    assert "tool.started" in event_types
    assert event_types[-1] == "task.failed"


def test_computer_approval_fails_if_device_grant_is_revoked(computer_api, computer_headers):
    client, app, adapter, _ = computer_api
    assert _connect(client, computer_headers).status_code == 200
    task = _submit(client, computer_headers).json()
    with app.state.session_factory() as session:
        session.delete(session.get(ComputerUseSessionRecord, "local-windows-device"))
        session.commit()

    response = client.post(
        f"/api/v1/approvals/{task['approval']['approval_id']}/decision",
        headers=computer_headers,
        json={"decision": "approve", "idempotency_key": "approval-after-revoke"},
    )
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "tool_permission_required"
    assert adapter.typed == []


def test_other_user_cannot_view_connect_or_revoke_device_session(
    computer_api, computer_headers, monkeypatch
):
    from aster_backend import auth

    client, app, adapter, _ = computer_api
    assert _connect(client, computer_headers).status_code == 200
    monkeypatch.setattr(
        auth,
        "_verify_supabase_token",
        lambda _token, _settings: Actor("another-computer-user", frozenset({"agent:use"})),
    )
    other_headers = {"Authorization": "Bearer another-test-token"}
    status = client.get("/api/v1/integrations/computer-use/session", headers=other_headers)
    assert status.status_code == 200
    assert status.json()["active"] is False
    conflict = _connect(client, other_headers)
    assert conflict.status_code == 409
    assert conflict.json()["detail"]["code"] == "computer_device_owned_by_another_user"
    revoked = client.delete("/api/v1/integrations/computer-use/session", headers=other_headers)
    assert revoked.status_code == 200
    assert adapter.control_active is True


def test_computer_approval_is_bound_to_the_exact_text(computer_api, computer_headers):
    client, app, adapter, _ = computer_api
    assert _connect(client, computer_headers).status_code == 200
    task = _submit(client, computer_headers).json()
    with app.state.session_factory() as session:
        # Mutate stored parameters without updating their approval hash.
        from aster_backend.models import ApprovalRecord

        approval = session.get(ApprovalRecord, task["approval"]["approval_id"])
        approval.parameters = {**approval.parameters, "text": "A different document"}
        session.commit()

    response = client.post(
        f"/api/v1/approvals/{task['approval']['approval_id']}/decision",
        headers=computer_headers,
        json={"decision": "approve", "idempotency_key": "approval-changed-text"},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "approval_action_changed"
    assert adapter.typed == []


class _FakeStop:
    def __init__(self, stopped=False):
        self.is_stopped = stopped


class _FakeEditor:
    def __init__(self, runtime_id=(1, 2, 3)):
        self.element_info = SimpleNamespace(runtime_id=runtime_id)
        self.value = ""
        self.focused = False
        self.writes = []

    def is_visible(self):
        return True

    def is_enabled(self):
        return True

    def get_value(self):
        return self.value

    def window_text(self):
        return self.value

    def has_keyboard_focus(self):
        return self.focused

    def set_focus(self):
        self.focused = True

    def set_edit_text(self, text):
        self.value = text
        self.writes.append(text)


class _FakeWindow:
    def __init__(self, handle, process_id, editor, title=WINDOW_TITLE, tabs=()):
        self.handle = handle
        self.element_info = SimpleNamespace(process_id=process_id)
        self.editor = editor
        self.title = title
        self.tabs = list(tabs)
        self.visible = True
        self.enabled = True
        self.foreground = None

    def window_text(self):
        return self.title

    def wait(self, _state, timeout):
        assert timeout > 0

    def is_visible(self):
        return self.visible

    def is_enabled(self):
        return self.enabled

    def descendants(self, *, control_type):
        return [self.editor] if control_type == "Edit" else self.tabs

    def set_focus(self):
        self.foreground = self.handle


class _FakeTab:
    def __init__(self, runtime_id, title, selected):
        self.element_info = SimpleNamespace(runtime_id=runtime_id)
        self.title = title
        self.selected = selected

    def is_visible(self):
        return True

    def is_selected(self):
        return self.selected

    def window_text(self):
        return self.title


class _FakeDesktop:
    def __init__(self, windows):
        self._windows = windows

    def windows(self):
        return self._windows


def test_packaged_notepad_activation_uses_registered_aumid_and_returns_pid(monkeypatch):
    import sys
    from types import ModuleType

    calls = {}

    class FakeIUnknown:
        pass

    class FakeActivationManager:
        def ActivateApplication(self, app_user_model_id, arguments, options):
            calls["activation"] = (app_user_model_id, arguments, options)
            return (54321,)

    def create_object(clsid, **kwargs):
        calls["factory"] = (clsid, kwargs)
        return FakeActivationManager()

    fake_comtypes = ModuleType("comtypes")
    fake_comtypes.CLSCTX_LOCAL_SERVER = 4
    fake_comtypes.COMMETHOD = lambda *args: args
    fake_comtypes.GUID = lambda value: value
    fake_comtypes.IUnknown = FakeIUnknown
    fake_client = ModuleType("comtypes.client")
    fake_client.CreateObject = create_object
    fake_comtypes.client = fake_client
    monkeypatch.setitem(sys.modules, "comtypes", fake_comtypes)
    monkeypatch.setitem(sys.modules, "comtypes.client", fake_client)

    assert _activate_packaged_notepad_process() == 54321
    assert calls["activation"] == (NOTEPAD_AUMID, "", 0)
    assert calls["factory"][0] == "{45BA127D-10A8-46EA-8AB7-56EA9078943C}"
    assert calls["factory"][1]["clsctx"] == 4


def test_new_notepad_window_is_bound_to_activation_pid_and_new_handle(monkeypatch, tmp_path):

    system32 = tmp_path / "System32"
    system32.mkdir()
    (system32 / "notepad.exe").write_bytes(b"test executable placeholder")
    monkeypatch.setenv("WINDIR", str(tmp_path))

    existing_editor = _FakeEditor(runtime_id=(9, 9, 9))
    existing_window = _FakeWindow(101, 54321, existing_editor, title="Existing - Notepad")
    new_editor = _FakeEditor(runtime_id=(1, 2, 3))
    new_window = _FakeWindow(202, 54321, new_editor)
    desktops = iter(
        [
            _FakeDesktop([existing_window]),
            _FakeDesktop([existing_window, new_window]),
        ]
    )
    adapter = WindowsNotepadAdapter()
    adapter._is_windows = lambda: True
    adapter.emergency_stop = _FakeStop(stopped=False)
    adapter._desktop = lambda: next(desktops)
    adapter._launch_notepad_process = lambda _executable: 54321
    adapter._editor = lambda window: window.editor
    adapter._tab_snapshot = lambda _window: (0, None, None)

    result = adapter.open_notepad(
        ToolContext("computer-user", "notepad-launch-task"), lambda _context: True
    )

    assert result["launched_by_aster"] is True
    target = adapter._targets[result["target_id"]]
    assert target.window_handle == 202
    assert target.process_id == 54321
    assert existing_editor.writes == []


def _desktop_adapter(target_window, other_window=None, target_runtime_id=None):
    adapter = WindowsNotepadAdapter()
    adapter._is_windows = lambda: True
    adapter.emergency_stop = _FakeStop()
    windows = [target_window, *([other_window] if other_window else [])]
    adapter._desktop = lambda: _FakeDesktop(windows)
    adapter._foreground_handle = lambda: target_window.foreground or 0
    target = _NotepadTarget(
        target_id=TARGET_ID,
        document_id=DOCUMENT_ID,
        user_id="computer-user",
        task_id="notepad-task",
        process_id=target_window.element_info.process_id,
        window_handle=target_window.handle,
        window_title=target_window.title,
        editor_runtime_id=tuple(target_runtime_id or target_window.editor.element_info.runtime_id),
        tab_count=adapter._tab_snapshot(target_window)[0],
        selected_tab_runtime_id=adapter._tab_snapshot(target_window)[1],
        selected_tab_title=adapter._tab_snapshot(target_window)[2],
        expires_at=time.monotonic() + 300,
    )
    adapter._targets[TARGET_ID] = target
    return adapter


def test_uia_action_only_writes_to_its_bound_window_when_two_windows_exist():
    target_editor = _FakeEditor()
    other_editor = _FakeEditor(runtime_id=(9, 8, 7))
    target_window = _FakeWindow(101, 201, target_editor)
    other_window = _FakeWindow(202, 302, other_editor)
    adapter = _desktop_adapter(target_window, other_window)

    result = adapter.prepare_text(
        target_id=TARGET_ID,
        document_id=DOCUMENT_ID,
        window_title=WINDOW_TITLE,
        text=TEST_TEXT,
        context=ToolContext("computer-user", "notepad-task"),
        authorization_is_active=lambda _context: True,
    )

    assert result["verified"] is True
    assert result["saved"] is False
    assert target_editor.value == TEST_TEXT
    assert other_editor.value == ""
    assert other_editor.writes == []


def test_uia_action_stops_when_bound_document_changes_or_loses_focus():
    editor = _FakeEditor(runtime_id=(7, 7, 8))
    window = _FakeWindow(101, 201, editor)
    adapter = _desktop_adapter(window, target_runtime_id=(1, 2, 3))

    with pytest.raises(ComputerUseError, match="computer_use_document_changed"):
        adapter.prepare_text(
            target_id=TARGET_ID,
            document_id=DOCUMENT_ID,
            window_title=WINDOW_TITLE,
            text=TEST_TEXT,
            context=ToolContext("computer-user", "notepad-task"),
            authorization_is_active=lambda _context: True,
        )
    assert editor.writes == []


def test_uia_action_stops_when_selected_notepad_tab_changes():
    editor = _FakeEditor()
    selected_tab = _FakeTab((3, 4, 5), "Untitled", True)
    another_tab = _FakeTab((6, 7, 8), "Notes", False)
    window = _FakeWindow(101, 201, editor, tabs=[selected_tab, another_tab])
    # Aster never launches a multi-tab window, but a tab may be opened after binding.
    window.tabs = [selected_tab]
    adapter = _desktop_adapter(window)
    window.tabs = [
        _FakeTab((3, 4, 5), "Untitled", False),
        _FakeTab((6, 7, 8), "Notes", True),
    ]

    with pytest.raises(ComputerUseError, match="computer_use_document_changed"):
        adapter.prepare_text(
            target_id=TARGET_ID,
            document_id=DOCUMENT_ID,
            window_title=WINDOW_TITLE,
            text=TEST_TEXT,
            context=ToolContext("computer-user", "notepad-task"),
            authorization_is_active=lambda _context: True,
        )
    assert editor.writes == []

    editor = _FakeEditor()
    window = _FakeWindow(101, 201, editor)
    window.set_focus = lambda: None
    adapter = _desktop_adapter(window)
    with pytest.raises(ComputerUseError, match="computer_use_target_not_focused"):
        adapter.prepare_text(
            target_id=TARGET_ID,
            document_id=DOCUMENT_ID,
            window_title=WINDOW_TITLE,
            text=TEST_TEXT,
            context=ToolContext("computer-user", "notepad-task"),
            authorization_is_active=lambda _context: True,
        )
    assert editor.writes == []


def test_uia_action_checks_active_session_immediately_before_input():
    editor = _FakeEditor()
    window = _FakeWindow(101, 201, editor)
    adapter = _desktop_adapter(window)
    authorization_checks = 0

    def authorization_is_active(_context):
        nonlocal authorization_checks
        authorization_checks += 1
        return authorization_checks == 1

    with pytest.raises(ComputerUseError, match="computer_use_stopped_before_input"):
        adapter.prepare_text(
            target_id=TARGET_ID,
            document_id=DOCUMENT_ID,
            window_title=WINDOW_TITLE,
            text=TEST_TEXT,
            context=ToolContext("computer-user", "notepad-task"),
            authorization_is_active=authorization_is_active,
        )
    assert editor.writes == []
