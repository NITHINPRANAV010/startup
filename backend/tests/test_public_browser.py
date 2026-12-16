from __future__ import annotations

import pytest

from aster_backend.agent import ModelTurn, ProposedToolCall
from aster_backend.public_browser import (
    PublicBrowserError,
    _clean_subprocess_environment,
    decode_screenshot,
    navigate_public_site,
)


class FakeModel:
    mode = "live"

    def __init__(self, turns):
        self.turns = iter(turns)
        self.seen = []

    def next_turn(self, command, tools, observations):
        self.seen.append((command, tools, observations))
        return next(self.turns)


class FakeWorker:
    def __init__(self, observations, results):
        self.observations = iter(observations)
        self.results = iter(results)
        self.actions = []

    def start(self, start_url="https://docs.python.org/3.15/"):
        return next(self.observations)

    def act(self, action, **values):
        self.actions.append((action, values))
        return next(self.results)

    def wait_until_running(self):
        return None


def page(url="https://docs.python.org/3.15/library/asyncio.html", text="Asyncio runs tasks"):
    return {
        "title": "Asyncio",
        "url": url,
        "path": "/3.15/library/asyncio.html",
        "text": text,
        "links": [],
        "targets": [],
        "screenshot": "",
    }


def test_public_browser_requires_an_observed_quote_before_success():
    model = FakeModel(
        [
            ModelTurn(
                "",
                [
                    ProposedToolCall(
                        "browser_finish",
                        {
                            "answer": "Asyncio runs tasks.",
                            "evidence_quote": "Asyncio runs tasks",
                        },
                    )
                ],
            )
        ]
    )
    observed, finished = [], []
    result = navigate_public_site(
        model,
        "What does asyncio do?",
        FakeWorker([page()], []),
        on_observation=observed.append,
        on_finish=finished.append,
    )
    assert result["status"] == "verified"
    assert result["source_url"] == "https://docs.python.org/3.15/library/asyncio.html"
    assert result["source_evidence"] == "Asyncio runs tasks"
    assert observed and finished == [result]


def test_public_browser_does_not_accept_a_model_completion_without_evidence():
    model = FakeModel(
        [
            ModelTurn(
                "",
                [
                    ProposedToolCall(
                        "browser_finish",
                        {"answer": "Unverified claim", "evidence_quote": "Different quote"},
                    )
                ],
            )
        ]
    )
    with pytest.raises(PublicBrowserError, match="browser_source_evidence_not_found"):
        navigate_public_site(
            model,
            "Tell me something",
            FakeWorker([page()], []),
            on_observation=lambda _item: None,
            on_finish=lambda _item: pytest.fail("unverified result was emitted"),
        )


def test_public_browser_actions_use_dynamic_observed_targets():
    initial = page(text="Contents")
    initial["targets"] = [{"id": "t4", "kind": "link", "label": "Asyncio"}]
    after_click = page(text="The event loop executes tasks.")
    worker = FakeWorker(
        [initial, after_click],
        [{"status": "ok", "observation": after_click, "screenshot": ""}],
    )
    model = FakeModel(
        [
            ModelTurn(
                "Opening the relevant section.",
                [ProposedToolCall("browser_click", {"target_id": "t4"})],
            ),
            ModelTurn(
                "",
                [
                    ProposedToolCall(
                        "browser_finish",
                        {
                            "answer": "The event loop executes tasks.",
                            "evidence_quote": "The event loop executes tasks.",
                        },
                    )
                ],
            ),
        ]
    )
    result = navigate_public_site(
        model,
        "What executes tasks?",
        worker,
        on_observation=lambda _item: None,
        on_finish=lambda _item: None,
    )
    assert result["status"] == "verified"
    assert worker.actions == [("click", {"target_id": "t4"})]
    assert model.seen[1][2][-1]["browser_page"]["text"] == "The event loop executes tasks."


@pytest.mark.parametrize(
    "url",
    [
        "http://docs.python.org/3.15/",
        "https://docs.python.org/dev/",
        "https://127.0.0.1/3.15/",
        "https://169.254.169.254/latest/",
    ],
)
def test_public_browser_rejects_unapproved_observation_destinations(url):
    with pytest.raises(PublicBrowserError):
        navigate_public_site(
            FakeModel([]),
            "Research",
            FakeWorker([page(url=url)], []),
            on_observation=lambda _item: None,
            on_finish=lambda _item: None,
        )


def test_subprocess_environment_does_not_forward_backend_credentials(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-secret-that-must-not-leak")
    monkeypatch.setenv("SUPABASE_URL", "https://private.invalid")
    env = _clean_subprocess_environment()
    assert "GEMINI_API_KEY" not in env
    assert "SUPABASE_URL" not in env
    assert env["WSLENV"] == ""
    assert env["SYSTEMROOT"]


def test_screenshot_decoder_rejects_invalid_or_oversized_images():
    assert decode_screenshot({"screenshot": "%%"}) is None
    assert decode_screenshot({"screenshot": "A" * 600_001}) is None
    assert decode_screenshot({}) is None
