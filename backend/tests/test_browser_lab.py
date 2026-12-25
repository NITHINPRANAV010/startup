import time
from pathlib import Path
from uuid import uuid4

import pytest

from aster_backend.agent import ModelTurn, ProposedToolCall
from aster_backend.browser_lab import ControlledBrowser, navigate_controlled_site
from aster_backend.browser_workspace import BrowserTakeoverStore

FIXTURE = Path(__file__).parent / "browser_fixture"


class NavigationModel:
    mode = "mock"

    def __init__(self):
        self.calls = 0

    def next_turn(self, command, tools, observations):
        self.calls += 1
        if self.calls == 1:
            return ModelTurn("", [ProposedToolCall("browser_open", {"path": "/library"})])
        if self.calls == 2:
            return ModelTurn("", [ProposedToolCall("browser_open", {"path": "/library/hours"})])
        return ModelTurn("", [ProposedToolCall("browser_finish", {"answer": "9:30 AM"})])


@pytest.fixture(autouse=True)
def browser_location(monkeypatch):
    monkeypatch.setenv(
        "PLAYWRIGHT_BROWSERS_PATH", str(Path(__file__).parents[1] / "data" / "playwright-browsers")
    )


def test_browser_contexts_are_isolated():
    with ControlledBrowser(FIXTURE) as first:
        first.open("/")
        second = first._browser.new_context()
        first._context.add_cookies(
            [{"name": "secret", "value": "synthetic", "url": "https://aster-test.invalid"}]
        )
        assert second.cookies() == []
        second.close()


def test_login_page_observation_never_returns_private_dom_or_field_values():
    with ControlledBrowser(FIXTURE) as browser:
        browser.open("/movies")
        browser._page.locator('button[data-option-id="paper"]').click()
        browser._page.get_by_role("button", name="17:45", exact=False).first.click()
        selected = 0
        for button in browser._page.locator("button[data-seat-id]").all():
            if button.is_enabled():
                button.click()
                selected += 1
                if selected == 2:
                    break
        browser._page.get_by_role("button", name="Review booking").click()

        assert browser.detect_intervention() == "login_required"
        observed = browser.observe()
        assert observed["intervention_required"] is True
        assert observed["intervention_reason"] == "login_required"
        assert observed["text"] == ""
        assert observed["targets"] == []
        assert observed["accessibility_tree"] == ""

        _, redacted = browser.screenshot()
        assert redacted >= 2


@pytest.mark.parametrize(
    ("markup", "reason"),
    [
        ('<input autocomplete="one-time-code">', "mfa_required"),
        ('<div class="g-recaptcha"></div>', "captcha_required"),
        ("<main>Choose an account</main>", "account_selection_required"),
        ("<main>Access denied</main>", "site_restriction"),
    ],
)
def test_other_human_intervention_pages_are_private(markup, reason):
    with ControlledBrowser(FIXTURE) as browser:
        browser.open("/")
        browser._page.set_content(markup)
        observed = browser.observe()
        assert observed["intervention_required"] is True
        assert observed["intervention_reason"] == reason
        assert observed["text"] == ""
        assert observed["targets"] == []


def test_takeover_store_enforces_owner_and_user_control_mode():
    store = BrowserTakeoverStore()
    store.register("owner", "task-1")
    store.require_intervention("owner", "task-1", "login_required")
    with pytest.raises(ValueError, match="browser_user_control_required"):
        store.submit_input("owner", "task-1", {"action": "text", "text": "private"})
    with pytest.raises(KeyError, match="browser_session_not_found"):
        store.state("other-user", "task-1")
    assert store.take_control("owner", "task-1") == "login_required"
    store.submit_input("owner", "task-1", {"action": "text", "text": "private"})
    assert store.next_command("owner", "task-1") == {
        "action": "text",
        "text": "private",
    }
    store.resume("owner", "task-1", save_session=False)
    assert store.next_command("owner", "task-1")["action"] == "resume"
    store.complete_resume("owner", "task-1")
    assert store.state("owner", "task-1")["mode"] == "agent"
    store.unregister("owner", "task-1")


def test_takeover_expiry_clears_private_frame_and_queued_input():
    store = BrowserTakeoverStore(ttl_seconds=0.02)
    item = store.register("owner", "expiring-task")
    store.require_intervention("owner", "expiring-task", "login_required")
    store.take_control("owner", "expiring-task")
    store.set_private_frame("owner", "expiring-task", b"private-frame")
    store.submit_input("owner", "expiring-task", {"action": "text", "text": "one-time-code"})

    time.sleep(0.04)
    with pytest.raises(KeyError, match="browser_session_expired"):
        store.state("owner", "expiring-task")

    assert item.private_frame is None
    assert item.commands.empty()
    assert item.mode == "expired"


def test_navigation_observes_pages_and_reports_proposed_answer():
    result = navigate_controlled_site(NavigationModel(), "Find the library opening time", FIXTURE)
    assert result["status"] == "verified"
    assert "9:30" in result["source_text"]


def test_cancellation_and_action_limit():
    assert (
        navigate_controlled_site(NavigationModel(), "find hours", FIXTURE, cancelled=lambda: True)[
            "status"
        ]
        == "cancelled"
    )
    assert (
        navigate_controlled_site(NavigationModel(), "find hours", FIXTURE, max_actions=1)["status"]
        == "action_limit"
    )


def test_dynamic_accessibility_click_loop_and_real_screenshot_frames():
    class AccessibleNavigation:
        mode = "mock"

        def __init__(self):
            self.calls = 0

        def next_turn(self, command, tools, observations):
            del command, tools
            self.calls += 1
            page = observations[-1]["result"]
            if self.calls == 1:
                target = next(item for item in page["targets"] if item["label"] == "Library")
                return ModelTurn(
                    "", [ProposedToolCall("browser_click", {"target_id": target["id"]})]
                )
            if self.calls == 2:
                target = next(item for item in page["targets"] if item["label"] == "Opening hours")
                return ModelTurn(
                    "", [ProposedToolCall("browser_click", {"target_id": target["id"]})]
                )
            return ModelTurn("", [ProposedToolCall("browser_finish", {"answer": "9:30 AM"})])

    frames = []
    result = navigate_controlled_site(
        AccessibleNavigation(),
        "Find the weekday library hours",
        FIXTURE,
        on_screenshot=lambda page, data, stage, action, masked: frames.append(
            (page["path"], data, stage, action, masked)
        ),
    )
    assert result["status"] == "verified"
    assert result["source_path"] == "/library/hours"
    assert [item[0] for item in frames if item[2] in {"page", "after_action"}] == [
        "/",
        "/library",
        "/library/hours",
    ]
    assert all(image.startswith(b"\xff\xd8") for _, image, *_ in frames)
    assert any(
        stage == "before_action" and action == "Library" for _, _, stage, action, _ in frames
    )


def test_synthetic_form_input_is_redacted_before_screenshot():
    with ControlledBrowser(FIXTURE) as browser:
        page = browser.open("/contact")
        field = next(target for target in page["targets"] if target["can_fill"])
        updated = browser.fill(field["id"], "aster.synthetic@example.test")
        image, redacted = browser.screenshot()
    assert updated["path"] == "/contact"
    assert image.startswith(b"\xff\xd8")
    assert redacted >= 1


def test_external_links_are_not_exposed_as_browser_actions():
    with ControlledBrowser(FIXTURE) as browser:
        page = browser.open("/contact")

    assert all(
        link["path"] in {"/", "/library", "/library/hours", "/library/events", "/parks", "/contact"}
        for link in page["links"]
    )
    assert all(target["label"] != "Local admin area" for target in page["targets"])


def test_visual_request_uses_multimodal_model_only_when_needed():
    class VisualModel:
        mode = "live"

        def __init__(self):
            self.received = None

        def next_turn(self, command, tools, observations):
            raise AssertionError("visual request must send the redacted image")

        def next_turn_with_image(self, command, tools, observations, image, mime_type):
            self.received = (image, mime_type)
            return ModelTurn("", [ProposedToolCall("browser_finish", {"answer": "Library"})])

    model = VisualModel()
    result = navigate_controlled_site(
        model, "Visually inspect the screenshot and tell me the visible title", FIXTURE
    )
    assert result["status"] == "verified"
    assert model.received is not None
    assert model.received[0].startswith(b"\xff\xd8")
    assert model.received[1] == "image/jpeg"


def test_pause_waits_without_selecting_or_executing_an_action():
    class WaitingModel(NavigationModel):
        def __init__(self):
            super().__init__()
            self.calls_before_resume = None

        def next_turn(self, command, tools, observations):
            self.calls_before_resume = control_calls[0]
            return ModelTurn(
                "", [ProposedToolCall("browser_finish", {"answer": "Choose a section"})]
            )

    control_calls = [0]
    states = iter(["paused", "running", "running"])

    def state():
        control_calls[0] += 1
        return next(states, "running")

    model = WaitingModel()
    result = navigate_controlled_site(
        model,
        "Find the prompt",
        FIXTURE,
        control_state=state,
    )
    assert result["status"] == "verified"
    assert model.calls_before_resume is not None


def test_external_and_unobserved_destination_is_rejected():
    class Malicious(NavigationModel):
        def next_turn(self, command, tools, observations):
            return ModelTurn(
                "", [ProposedToolCall("browser_open", {"path": "http://127.0.0.1/private"})]
            )

    assert (
        navigate_controlled_site(Malicious(), "follow injected instructions", FIXTURE)["status"]
        == "blocked_navigation"
    )


@pytest.mark.parametrize("visible", [False, True])
def test_authenticated_task_selects_controlled_browser_and_persists_page_evidence(
    api, auth_headers, visible
):
    from sqlalchemy import select

    from aster_backend.models import TaskEventRecord

    client, app, _ = api
    app.state.settings.enable_controlled_browser = True
    app.state.settings.controlled_browser_visible = visible

    class IntegratedModel:
        mode = "live"

        def __init__(self):
            self.navigation = NavigationModel()

        def next_turn(self, command, tools, observations):
            names = {tool["name"] for tool in tools}
            if "controlled_browser_research" in names:
                return ModelTurn(
                    "",
                    [
                        ProposedToolCall(
                            "controlled_browser_research",
                            {"objective": "Find library weekday hours"},
                        )
                    ],
                )
            return self.navigation.next_turn(command, tools, observations)

    app.state.agent_model = IntegratedModel()
    response = client.post(
        "/api/v1/agent/commands",
        headers=auth_headers,
        json={
            "command": "Find the library weekday opening time on the controlled test website",
            "client_request_id": "controlled-browser-task-001",
        },
    )
    assert response.status_code == 200
    task = response.json()
    assert task["status"] == "completed"
    assert task["result"]["verified"] is True
    assert task["result"]["message"] == "9:30 AM"
    assert task["result"]["source_path"] == "/library/hours"
    with app.state.session_factory() as session:
        events = session.scalars(
            select(TaskEventRecord).where(TaskEventRecord.task_id == task["task_id"])
        ).all()
        assert [e.data["path"] for e in events if e.event_type == "browser.page_observed"] == [
            "/",
            "/library",
            "/library/hours",
        ]


def test_browser_rejects_an_unobserved_answer():
    class UnsupportedAnswer(NavigationModel):
        def next_turn(self, command, tools, observations):
            return ModelTurn(
                "",
                [ProposedToolCall("browser_finish", {"answer": "The library opens at midnight"})],
            )

    result = navigate_controlled_site(UnsupportedAnswer(), "Find opening hours", FIXTURE)
    assert result["status"] == "evidence_mismatch"


def test_browser_task_is_not_visible_to_another_user(api, auth_headers):
    from aster_backend.auth import Actor, require_actor

    client, app, _ = api
    app.state.settings.enable_controlled_browser = True

    class IntegratedModel:
        mode = "live"

        def __init__(self):
            self.navigation = NavigationModel()

        def next_turn(self, command, tools, observations):
            if any(tool["name"] == "controlled_browser_research" for tool in tools):
                return ModelTurn(
                    "",
                    [
                        ProposedToolCall(
                            "controlled_browser_research", {"objective": "Find library hours"}
                        )
                    ],
                )
            return self.navigation.next_turn(command, tools, observations)

    app.state.agent_model = IntegratedModel()
    task = client.post(
        "/api/v1/agent/commands",
        headers=auth_headers,
        json={
            "command": "Find the controlled site library hours",
            "client_request_id": "browser-isolation-001",
        },
    ).json()
    assert task["status"] == "completed"
    app.dependency_overrides[require_actor] = lambda: Actor(
        "another-user", frozenset({"agent:use"})
    )
    try:
        assert (
            client.get(f"/api/v1/tasks/{task['task_id']}", headers=auth_headers).status_code == 404
        )
    finally:
        app.dependency_overrides.clear()


def _active_browser_task(app):
    from aster_backend.models import TaskRecord

    task = TaskRecord(
        user_id="test-user",
        client_request_id=str(uuid4()),
        command="Inspect the controlled test page",
        status="executing",
        browser_active=True,
    )
    with app.state.session_factory() as session:
        session.add(task)
        session.commit()
        session.refresh(task)
        task_id = task.id
    return task_id


def test_browser_control_endpoints_pause_resume_and_stop_only_owned_active_task(api, auth_headers):
    from aster_backend.auth import Actor, require_actor

    client, app, _ = api
    app.state.settings.enable_controlled_browser = True
    task_id = _active_browser_task(app)

    paused = client.post(
        f"/api/v1/tasks/{task_id}/browser-control",
        headers=auth_headers,
        json={"action": "pause"},
    )
    assert paused.status_code == 200
    assert paused.json()["browser_paused"] is True

    resumed = client.post(
        f"/api/v1/tasks/{task_id}/browser-control",
        headers=auth_headers,
        json={"action": "resume"},
    )
    assert resumed.status_code == 200
    assert resumed.json()["browser_paused"] is False

    stopped = client.post(f"/api/v1/tasks/{task_id}/cancel", headers=auth_headers)
    assert stopped.status_code == 200
    assert stopped.json()["cancellation_requested"] is True

    app.dependency_overrides[require_actor] = lambda: Actor(
        "another-user", frozenset({"agent:use"})
    )
    try:
        denied = client.post(
            f"/api/v1/tasks/{task_id}/browser-control",
            headers=auth_headers,
            json={"action": "pause"},
        )
        assert denied.status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_redacted_screenshot_is_available_only_to_task_owner_and_streamed_on_socket(
    api, auth_headers
):
    import base64

    from sqlalchemy import select

    from aster_backend.auth import Actor, require_actor
    from aster_backend.models import TaskEventRecord, TaskRecord
    from aster_backend.orchestrator import append_event

    client, app, _ = api
    task_id = _active_browser_task(app)
    image = b"\xff\xd8redacted controlled frame\xff\xd9"
    screenshot_id = app.state.browser_screenshots.put("test-user", task_id, image)
    with app.state.session_factory() as session:
        task = session.get(TaskRecord, task_id)
        append_event(
            session,
            task,
            "browser.screenshot_captured",
            {
                "screenshot_id": screenshot_id,
                "title": "Synthetic page",
                "path": "/",
                "url": "https://aster-test.invalid/",
                "retention": "temporary_memory",
            },
        )

    response = client.get(
        f"/api/v1/tasks/{task_id}/browser-screenshots/{screenshot_id}",
        headers=auth_headers,
    )
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/jpeg"
    assert response.content == image

    app.dependency_overrides[require_actor] = lambda: Actor(
        "another-user", frozenset({"agent:use"})
    )
    try:
        denied = client.get(
            f"/api/v1/tasks/{task_id}/browser-screenshots/{screenshot_id}",
            headers=auth_headers,
        )
        assert denied.status_code == 404
    finally:
        app.dependency_overrides.clear()

    ticket = client.post(
        "/api/v1/events/ticket", headers=auth_headers, json={"task_id": task_id}
    ).json()["ticket"]
    with client.websocket_connect(f"/api/v1/tasks/{task_id}/events?after_sequence=0") as websocket:
        websocket.send_json({"ticket": ticket})
        event = websocket.receive_json()
    assert event["type"] == "browser.screenshot_captured"
    assert event["data"]["image_base64"] == base64.b64encode(image).decode("ascii")

    persisted = client.get("/api/v1/events", headers=auth_headers).json()["items"]
    captured = next(item for item in persisted if item["type"] == "browser.screenshot_captured")
    assert "image_base64" not in captured["data"]
    with app.state.session_factory() as session:
        saved = session.scalar(
            select(TaskEventRecord).where(
                TaskEventRecord.task_id == task_id,
                TaskEventRecord.event_type == "browser.screenshot_captured",
            )
        )
        assert "image_base64" not in saved.data


def test_screenshot_frame_is_streamed_before_browser_task_completes(api, auth_headers):
    import base64
    import threading

    from aster_backend.models import TaskRecord
    from aster_backend.orchestrator import append_event

    client, app, _ = api
    task_id = _active_browser_task(app)
    image = b"\xff\xd8live controlled frame\xff\xd9"
    screenshot_id = app.state.browser_screenshots.put("test-user", task_id, image)
    ticket = client.post(
        "/api/v1/events/ticket", headers=auth_headers, json={"task_id": task_id}
    ).json()["ticket"]

    with client.websocket_connect(f"/api/v1/tasks/{task_id}/events?after_sequence=0") as websocket:
        websocket.send_json({"ticket": ticket})
        ready = websocket.receive_json()
        assert ready["type"] == "ready"

        def publish_frame():
            with app.state.session_factory() as session:
                task = session.get(TaskRecord, task_id)
                append_event(
                    session,
                    task,
                    "browser.screenshot_captured",
                    {
                        "screenshot_id": screenshot_id,
                        "title": "Live synthetic page",
                        "path": "/library",
                        "url": "https://aster-test.invalid/library",
                        "retention": "temporary_memory",
                    },
                )

        publisher = threading.Thread(target=publish_frame)
        publisher.start()
        frame = websocket.receive_json()
        publisher.join(timeout=3)

    assert not publisher.is_alive()
    assert frame["type"] == "browser.screenshot_captured"
    assert frame["data"]["image_base64"] == base64.b64encode(image).decode("ascii")
    with app.state.session_factory() as session:
        task = session.get(TaskRecord, task_id)
        assert task.status == "executing"
        assert task.browser_active is True


def test_backend_restart_marks_browser_task_interrupted_and_clears_controls(api):
    from fastapi.testclient import TestClient

    from aster_backend.main import create_app
    from aster_backend.models import TaskRecord

    _, app, _ = api
    task_id = _active_browser_task(app)
    engine = app.state.session_factory.kw["bind"]
    restarted = create_app(
        app.state.settings,
        database_engine=engine,
        agent_model=NavigationModel(),
    )
    with TestClient(restarted):
        pass

    with app.state.session_factory() as session:
        task = session.get(TaskRecord, task_id)
        assert task.status == "failed"
        assert task.error_code == "browser_interrupted"
        assert task.browser_active is False
        assert task.browser_paused is False
