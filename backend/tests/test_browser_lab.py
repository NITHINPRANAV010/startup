from pathlib import Path

import pytest

from aster_backend.agent import ModelTurn, ProposedToolCall
from aster_backend.browser_lab import ControlledBrowser, navigate_controlled_site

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


def test_authenticated_task_selects_controlled_browser_and_persists_page_evidence(
    api, auth_headers
):
    from sqlalchemy import select

    from aster_backend.models import TaskEventRecord

    client, app, _ = api
    app.state.settings.enable_controlled_browser = True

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
