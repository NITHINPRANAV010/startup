import hashlib
import threading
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
    _NativeNotepadWindow,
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
        self.selected_manual_targets = []
        self.manual_selection = False
        self.emergency_stop = SimpleNamespace(is_stopped=True)

    def activate_control(self):
        self.control_active = True
        self.emergency_stop.is_stopped = False

    def deactivate_control(self):
        self.control_active = False
        self.emergency_stop.is_stopped = True

    def list_manual_targets(self, user_id):
        return [
            {
                "candidate_id": f"{user_id}-candidate",
                "window_id": 202,
                "window_title": WINDOW_TITLE,
                "tab_title": "Untitled",
                "tab_count": 1,
            }
        ]

    def select_manual_target(self, user_id, candidate_id):
        self.selected_manual_targets.append((user_id, candidate_id))
        return {
            "selected": True,
            "window_id": 202,
            "window_title": WINDOW_TITLE,
            "tab_title": "Untitled",
            "expires_in_seconds": 120,
        }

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
            "launched_by_aster": not self.manual_selection,
            "manually_selected": self.manual_selection,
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


def test_manual_target_selection_requires_active_user_session_and_explicit_confirmation(
    computer_api, computer_headers, monkeypatch
):
    from aster_backend import auth

    client, _app, adapter, _model = computer_api
    targets_url = "/api/v1/integrations/computer-use/notepad-targets"
    assert client.get(targets_url, headers=computer_headers).status_code == 403
    assert _connect(client, computer_headers).status_code == 200

    listed = client.get(targets_url, headers=computer_headers)
    assert listed.status_code == 200
    candidate = listed.json()["items"][0]
    selection_url = f"{targets_url}/{candidate['candidate_id']}/select"
    not_confirmed = client.post(selection_url, headers=computer_headers, json={"confirm": False})
    assert not_confirmed.status_code == 422
    selected = client.post(selection_url, headers=computer_headers, json={"confirm": True})
    assert selected.status_code == 200
    assert selected.json()["selected"] is True
    assert adapter.selected_manual_targets == [("computer-user", candidate["candidate_id"])]
    monkeypatch.setattr(
        auth,
        "_verify_supabase_token",
        lambda _token, _settings: Actor("other-user", frozenset({"agent:use"})),
    )
    other = client.get(targets_url, headers={"Authorization": "Bearer other-token"})
    assert other.status_code == 403
    assert adapter.selected_manual_targets == [("computer-user", candidate["candidate_id"])]


def test_manually_selected_blank_target_still_requires_exact_text_approval(
    computer_api, computer_headers
):
    client, _app, adapter, _model = computer_api
    assert _connect(client, computer_headers).status_code == 200
    adapter.manual_selection = True

    task = _submit(client, computer_headers).json()

    assert task["status"] == "waiting_for_approval"
    assert task["approval"]["action"] == "computer_prepare_notepad_text"
    assert task["approval"]["parameters"]["text"] == TEST_TEXT
    assert adapter.typed == []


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
        self.element_info = SimpleNamespace(
            runtime_id=runtime_id,
            class_name="Edit",
            control_type="Edit",
        )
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


class _FakeValuePattern:
    def __init__(self, value="", read_only=False):
        self.CurrentValue = value
        self.CurrentIsReadOnly = read_only
        self.writes = []

    def SetValue(self, text):
        if self.CurrentIsReadOnly:
            raise RuntimeError("value pattern is read only")
        self.CurrentValue = text
        self.writes.append(text)


class _FakeDocumentEditor:
    def __init__(self, runtime_id=(7, 8, 9), read_only=False):
        self.element_info = SimpleNamespace(
            runtime_id=runtime_id,
            class_name="RichEditD2DPT",
            control_type="Document",
        )
        self.iface_value = _FakeValuePattern(read_only=read_only)
        self.focused = False

    def is_visible(self):
        return True

    def is_enabled(self):
        return True

    def has_keyboard_focus(self):
        return self.focused

    def set_focus(self):
        self.focused = True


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

    def wrapper_object(self):
        return self

    def is_visible(self):
        return self.visible

    def is_enabled(self):
        return self.enabled

    def descendants(self, *, control_type):
        if control_type == self.editor.element_info.control_type:
            return [self.editor]
        return self.tabs if control_type == "TabItem" else []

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
    def __init__(self, windows, resolvable_windows=None):
        self._windows = windows
        all_windows = resolvable_windows if resolvable_windows is not None else windows
        self._by_handle = {window.handle: window for window in all_windows}

    def windows(self):
        return self._windows

    def window(self, *, handle):
        return self._by_handle[handle]


def test_packaged_notepad_document_uses_uia_value_pattern_for_readback_and_exact_text():
    editor = _FakeDocumentEditor()
    window = _FakeWindow(202, 54321, editor)
    adapter = WindowsNotepadAdapter()

    selected = adapter._editor(window)
    assert selected is editor
    assert WindowsNotepadAdapter._read_text(selected) == ""

    result = adapter._bind_task_target(
        context=ToolContext("computer-user", "packaged-document-task"),
        window=window,
        process_id=54321,
        editor=selected,
        manually_selected=False,
    )
    assert result["control_types"] == ["Document"]

    WindowsNotepadAdapter._write_text(selected, TEST_TEXT)

    assert editor.iface_value.writes == [TEST_TEXT]
    assert WindowsNotepadAdapter._read_text(selected) == TEST_TEXT


def test_packaged_notepad_read_only_document_is_rejected_before_writing():
    editor = _FakeDocumentEditor(read_only=True)
    window = _FakeWindow(202, 54321, editor)

    with pytest.raises(ComputerUseError, match="computer_use_notepad_editor_read_only"):
        WindowsNotepadAdapter._editor(window)

    assert editor.iface_value.writes == []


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


def test_new_notepad_window_uses_native_delta_when_uia_lags_and_activation_pid_is_transient(
    monkeypatch, tmp_path
):

    system32 = tmp_path / "System32"
    system32.mkdir()
    (system32 / "notepad.exe").write_bytes(b"test executable placeholder")
    monkeypatch.setenv("WINDIR", str(tmp_path))

    existing_editor = _FakeEditor(runtime_id=(9, 9, 9))
    existing_window = _FakeWindow(101, 54321, existing_editor, title="Existing - Notepad")
    new_editor = _FakeEditor(runtime_id=(1, 2, 3))
    # Packaged-app activation can return a broker PID that is not the process
    # owning the new Notepad HWND.
    new_window = _FakeWindow(202, 98765, new_editor)
    # UIA's desktop list has not exposed HWND 202 yet, while direct lookup by
    # the native HWND already resolves the exact newly-created window.
    desktop = _FakeDesktop([existing_window], resolvable_windows=[existing_window, new_window])
    before_snapshot = (_NativeNotepadWindow(101, 54321, True),)
    after_snapshot = (
        _NativeNotepadWindow(101, 54321, True),
        _NativeNotepadWindow(202, 98765, True),
    )
    snapshots = 0

    def native_snapshot():
        nonlocal snapshots
        snapshots += 1
        return before_snapshot if snapshots == 1 else after_snapshot

    adapter = WindowsNotepadAdapter()
    adapter._is_windows = lambda: True
    adapter.emergency_stop = _FakeStop(stopped=False)
    adapter._desktop = lambda: desktop
    adapter._native_notepad_windows = native_snapshot
    adapter._launch_notepad_process = lambda _executable: 54321
    adapter._editor = lambda window: window.editor
    adapter._tab_snapshot = lambda _window: (0, None, None)

    result = adapter.open_notepad(
        ToolContext("computer-user", "notepad-launch-task"), lambda _context: True
    )

    assert result["launched_by_aster"] is True
    target = adapter._targets[result["target_id"]]
    assert target.window_handle == 202
    assert target.process_id == 98765
    assert existing_editor.writes == []


def test_multiple_new_native_notepad_windows_fail_closed_without_selecting_first(
    monkeypatch, tmp_path
):
    system32 = tmp_path / "System32"
    system32.mkdir()
    (system32 / "notepad.exe").write_bytes(b"test executable placeholder")
    monkeypatch.setenv("WINDIR", str(tmp_path))

    existing = _NativeNotepadWindow(101, 54321, True)
    added_a = _NativeNotepadWindow(202, 54321, True)
    added_b = _NativeNotepadWindow(303, 98765, True)
    snapshots = iter([(existing,), (existing, added_a, added_b)])
    adapter = WindowsNotepadAdapter()
    adapter._is_windows = lambda: True
    adapter.emergency_stop = _FakeStop(stopped=False)
    adapter._native_notepad_windows = lambda: next(snapshots)
    adapter._launch_notepad_process = lambda _executable: 54321

    with pytest.raises(ComputerUseError, match="computer_use_new_notepad_window_ambiguous"):
        adapter.open_notepad(
            ToolContext("computer-user", "ambiguous-notepad-task"), lambda _context: True
        )
    assert adapter._targets == {}


def test_existing_window_without_new_native_handle_is_never_rebound(monkeypatch, tmp_path):
    system32 = tmp_path / "System32"
    system32.mkdir()
    (system32 / "notepad.exe").write_bytes(b"test executable placeholder")
    monkeypatch.setenv("WINDIR", str(tmp_path))

    existing = _NativeNotepadWindow(101, 54321, True)
    adapter = WindowsNotepadAdapter()
    adapter._is_windows = lambda: True
    adapter.emergency_stop = _FakeStop(stopped=False)
    adapter._native_notepad_windows = lambda: (existing,)
    adapter._launch_notepad_process = lambda _executable: 54321
    clock = iter([0.0, 1.0, 12.0])
    monkeypatch.setattr("aster_backend.windows_computer_use.time.monotonic", lambda: next(clock))

    with pytest.raises(ComputerUseError, match="computer_use_new_notepad_window_unavailable"):
        adapter.open_notepad(
            ToolContext("computer-user", "reused-notepad-task"), lambda _context: True
        )
    assert adapter._targets == {}


def test_manual_target_selection_is_user_bound_blank_and_single_use():
    first_editor = _FakeEditor(runtime_id=(1, 1, 1))
    second_editor = _FakeEditor(runtime_id=(2, 2, 2))
    nonblank_editor = _FakeEditor(runtime_id=(3, 3, 3))
    nonblank_editor.value = "existing content"
    multi_tab_editor = _FakeEditor(runtime_id=(4, 4, 4))
    first_tab = _FakeTab((1, 2, 1), "Untitled", True)
    second_tab = _FakeTab((2, 2, 2), "Untitled", True)
    multi_tab_a = _FakeTab((4, 1, 1), "First", False)
    multi_tab_b = _FakeTab((4, 1, 2), "Second", True)
    first_window = _FakeWindow(101, 54321, first_editor, tabs=[first_tab])
    second_window = _FakeWindow(202, 54321, second_editor, tabs=[second_tab])
    nonblank_window = _FakeWindow(
        303, 54321, nonblank_editor, tabs=[_FakeTab((3, 3, 3), "Note", True)]
    )
    multi_tab_window = _FakeWindow(404, 54321, multi_tab_editor, tabs=[multi_tab_a, multi_tab_b])
    windows = [first_window, second_window, nonblank_window, multi_tab_window]
    adapter = WindowsNotepadAdapter()
    adapter.emergency_stop = _FakeStop(stopped=False)
    adapter._native_notepad_windows = lambda: tuple(
        _NativeNotepadWindow(window.handle, window.element_info.process_id, True)
        for window in windows
    )
    adapter._desktop = lambda: _FakeDesktop(windows)
    adapter._editor = lambda window: window.editor

    candidates = adapter.list_manual_targets("computer-user")

    assert [item["window_id"] for item in candidates] == [101, 202]
    other_candidates = adapter.list_manual_targets("other-user")
    assert other_candidates[0]["candidate_id"] != candidates[0]["candidate_id"]
    with pytest.raises(ComputerUseError, match="computer_use_manual_target_expired_or_unowned"):
        adapter.select_manual_target("other-user", candidates[0]["candidate_id"])

    selected = adapter.select_manual_target("computer-user", candidates[1]["candidate_id"])
    assert selected["window_id"] == 202
    adapter._launch_notepad_process = lambda _executable: pytest.fail(
        "a confirmed manual target should not launch another window"
    )
    result = adapter.open_notepad(
        ToolContext("computer-user", "manual-target-task"), lambda _context: True
    )

    assert result["manually_selected"] is True
    assert result["launched_by_aster"] is False
    target = adapter._targets[result["target_id"]]
    assert target.window_handle == 202
    assert target.editor_runtime_id == (2, 2, 2)
    assert first_editor.writes == []
    assert nonblank_editor.writes == []
    assert multi_tab_editor.writes == []


def test_independent_executor_observes_approves_and_writes_only_selected_document():
    selected_editor = _FakeEditor(runtime_id=(1, 2, 3))
    unrelated_editor = _FakeEditor(runtime_id=(9, 8, 7))
    selected_window = _FakeWindow(
        101,
        54321,
        selected_editor,
        tabs=[_FakeTab((1, 1, 1), "Untitled", True)],
    )
    unrelated_window = _FakeWindow(
        202,
        54321,
        unrelated_editor,
        title="Unrelated - Notepad",
        tabs=[_FakeTab((2, 2, 2), "Untitled", True)],
    )
    windows = [selected_window, unrelated_window]
    adapter = WindowsNotepadAdapter()
    adapter.emergency_stop = _FakeStop(stopped=False)
    adapter._native_notepad_windows = lambda: tuple(
        _NativeNotepadWindow(window.handle, window.element_info.process_id, True)
        for window in windows
    )
    uia_call_thread_ids = []

    def desktop_on_executor_thread():
        uia_call_thread_ids.append(threading.get_ident())
        return _FakeDesktop(windows)

    adapter._desktop = desktop_on_executor_thread
    adapter._editor = lambda window: window.editor
    adapter._foreground_handle = lambda: selected_window.handle
    caller_thread_id = threading.get_ident()
    context = ToolContext("computer-user", "independent-notepad-task")

    try:
        candidates = adapter.list_manual_targets("computer-user")
        assert {item["window_id"] for item in candidates} == {101, 202}
        selected = adapter.select_manual_target(
            "computer-user",
            next(item["candidate_id"] for item in candidates if item["window_id"] == 101),
        )
        assert selected["selected"] is True
        opened = adapter.open_notepad(context, lambda _context: True)
        observed = adapter.observe_notepad(opened["target_id"], opened["document_id"], context)
        assert observed["document_blank"] is True

        result = adapter.prepare_text(
            target_id=opened["target_id"],
            document_id=opened["document_id"],
            window_title=opened["window_title"],
            text=TEST_TEXT,
            context=context,
            authorization_is_active=lambda _context: True,
        )

        assert result["verified"] is True
        assert result["saved"] is False
        assert selected_editor.value == TEST_TEXT
        assert unrelated_editor.value == ""
        assert unrelated_editor.writes == []
        assert len(set(uia_call_thread_ids)) == 1
        assert uia_call_thread_ids[0] == adapter._uia_executor.thread_id
        assert uia_call_thread_ids[0] != caller_thread_id
    finally:
        adapter._uia_executor.close()


def test_manual_selection_is_consumed_and_rejected_if_document_changes():
    editor = _FakeEditor(runtime_id=(2, 2, 2))
    tab = _FakeTab((2, 2, 3), "Untitled", True)
    window = _FakeWindow(202, 54321, editor, tabs=[tab])
    adapter = WindowsNotepadAdapter()
    adapter.emergency_stop = _FakeStop(stopped=False)
    adapter._native_notepad_windows = lambda: (_NativeNotepadWindow(202, 54321, True),)
    adapter._desktop = lambda: _FakeDesktop([window])
    adapter._editor = lambda current_window: current_window.editor

    candidate = adapter.list_manual_targets("computer-user")[0]
    adapter.select_manual_target("computer-user", candidate["candidate_id"])
    editor.value = "user typed after selection"

    with pytest.raises(ComputerUseError, match="computer_use_manual_target_changed"):
        adapter.open_notepad(
            ToolContext("computer-user", "manual-target-changed-task"),
            lambda _context: True,
        )
    assert adapter._targets == {}
    assert adapter._selected_manual_candidate_by_user == {}


def test_manual_selection_is_rejected_if_the_selected_tab_changes():
    editor = _FakeEditor(runtime_id=(2, 2, 2))
    tab = _FakeTab((2, 2, 3), "Untitled", True)
    window = _FakeWindow(202, 54321, editor, tabs=[tab])
    adapter = WindowsNotepadAdapter()
    adapter.emergency_stop = _FakeStop(stopped=False)
    adapter._native_notepad_windows = lambda: (_NativeNotepadWindow(202, 54321, True),)
    adapter._desktop = lambda: _FakeDesktop([window])
    adapter._editor = lambda current_window: current_window.editor

    candidate = adapter.list_manual_targets("computer-user")[0]
    adapter.select_manual_target("computer-user", candidate["candidate_id"])
    window.tabs = [
        _FakeTab((2, 2, 3), "Untitled", False),
        _FakeTab((2, 2, 4), "New tab", True),
    ]

    with pytest.raises(ComputerUseError, match="computer_use_manual_target_changed"):
        adapter.open_notepad(
            ToolContext("computer-user", "manual-tab-changed-task"),
            lambda _context: True,
        )
    assert adapter._targets == {}
    assert editor.writes == []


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
