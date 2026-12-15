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
        return ModelTurn("The library opens at 9:30 AM.", [])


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
    assert result["status"] == "answer_proposed"
    assert "9:30" in result["observations"][-1]["result"]["text"]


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
