from __future__ import annotations

import base64

from sqlalchemy import select

import aster_backend.api as api_module
from aster_backend.agent import ModelTurn, ProposedToolCall
from aster_backend.models import TaskEventRecord


class PublicBrowserModel:
    mode = "live"

    def __init__(self):
        self.calls = 0

    def next_turn(self, command, tools, observations):
        self.calls += 1
        names = {tool["name"] for tool in tools}
        if self.calls == 1:
            assert "public_browser_research" in names
            return ModelTurn(
                "I will read the permitted official documentation.",
                [
                    ProposedToolCall(
                        "public_browser_research",
                        {"objective": "Find the asyncio task groups documentation."},
                    )
                ],
            )
        assert observations[-1]["browser_page"]["untrusted_page_content"] is True
        return ModelTurn(
            "",
            [
                ProposedToolCall(
                    "browser_finish",
                    {
                        "answer": "The page describes asyncio tasks.",
                        "evidence_quote": "Asyncio provides task groups.",
                    },
                )
            ],
        )


class FakePublicBrowserWorker:
    page = {
        "title": "Asyncio task groups",
        "url": "https://docs.python.org/3.15/library/asyncio-task.html",
        "path": "/3.15/library/asyncio-task.html",
        "text": "Asyncio provides task groups.",
        "links": [],
        "targets": [],
        "requires_input": False,
    }

    def __init__(self, *, distro, on_message):
        self.on_message = on_message
        self.closed = False
        self.distro = distro

    def start(self):
        self.on_message(
            {
                "type": "event",
                "event": "browser.navigation_started",
                "url": "https://docs.python.org/3.15/",
            }
        )
        self.on_message(
            {
                "type": "ready",
                "observation": self.page,
                "screenshot": base64.b64encode(b"jpeg-fixture").decode("ascii"),
            }
        )
        return {**self.page, "screenshot": base64.b64encode(b"jpeg-fixture").decode("ascii")}

    def wait_until_running(self):
        return None

    def close(self):
        self.closed = True


def test_authenticated_task_dynamically_selects_public_browser_and_persists_evidence(
    api, auth_headers, monkeypatch
):
    client, app, _ = api
    model = PublicBrowserModel()
    app.state.agent_model = model
    app.state.settings.enable_public_browser = True
    app.state.public_browser_status = "ready"
    workers = []

    def worker_factory(**kwargs):
        worker = FakePublicBrowserWorker(**kwargs)
        workers.append(worker)
        return worker

    monkeypatch.setattr(api_module, "WslBrowserWorker", worker_factory)
    response = client.post(
        "/api/v1/agent/commands",
        headers=auth_headers,
        json={
            "command": "Look up what Python documents about asyncio task groups.",
            "client_request_id": "public-browser-request-001",
        },
    )

    assert response.status_code == 200
    task = response.json()
    assert task["status"] == "completed"
    assert task["selected_tools"] == ["public_browser_research"]
    assert task["result"]["verified"] is True
    assert task["result"]["simulated"] is False
    assert task["result"]["source_url"].endswith("asyncio-task.html")
    assert task["result"]["source_evidence"] == "Asyncio provides task groups."
    assert workers and workers[0].closed

    with app.state.session_factory() as session:
        events = session.scalars(
            select(TaskEventRecord).where(TaskEventRecord.task_id == task["task_id"])
        ).all()
    event_types = [event.event_type for event in events]
    assert "browser.navigation_started" in event_types
    assert "browser.page_observed" in event_types
    assert "browser.screenshot_captured" in event_types
    assert "browser.result_verified" in event_types
    assert all("text" not in event.data for event in events)
    frame_event = next(
        event for event in events if event.event_type == "browser.screenshot_captured"
    )
    screenshot = app.state.browser_screenshots.get(
        "test-user", task["task_id"], frame_event.data["screenshot_id"]
    )
    assert screenshot == b"jpeg-fixture"
