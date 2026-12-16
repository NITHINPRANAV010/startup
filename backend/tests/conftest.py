from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

from aster_backend.agent import ModelTurn, ProposedToolCall
from aster_backend.config import Settings
from aster_backend.main import create_app


class CalendarTestModel:
    mode = "mock"

    def __init__(self, *, invalid: bool = False, reject_tool: bool = False):
        self.calls = 0
        self.invalid = invalid
        self.reject_tool = reject_tool

    def next_turn(self, command, tools, observations):
        self.calls += 1
        if self.reject_tool:
            return ModelTurn("", [ProposedToolCall("delete_everything", {})])
        if not observations and not self.invalid:
            return ModelTurn(
                "I will check the evening and propose a free slot.",
                [
                    ProposedToolCall(
                        "calendar_availability",
                        {
                            "date": (date.today() + timedelta(days=1)).isoformat(),
                            "time_window": "evening",
                            "duration_minutes": 30,
                            "timezone": "Asia/Kolkata",
                        },
                    )
                ],
            )
        result = next(
            (o["result"] for o in observations if o["tool"] == "calendar_availability"), None
        )
        if result:
            slot = result["available_slots"][0]
            return ModelTurn(
                "A free sample slot is ready for your review.",
                [
                    ProposedToolCall(
                        "calendar_create_event",
                        {
                            "title": "Team planning",
                            "start_at": slot["start_at"],
                            "end_at": slot["end_at"],
                            "timezone": "Asia/Kolkata",
                            "attendees": ["person@example.test"],
                        },
                    )
                ],
            )
        return ModelTurn(
            "",
            [
                ProposedToolCall(
                    "calendar_create_event",
                    {
                        "title": "Invalid meeting",
                        "start_at": "2026-12-13T20:00:00+05:30",
                        "end_at": "2026-12-13T19:00:00+05:30",
                        "timezone": "Asia/Kolkata",
                    },
                )
            ],
        )


@pytest.fixture
def api(tmp_path):
    # TestClient serves requests from another thread. A shared in-memory
    # StaticPool connection races with direct test sessions and can produce
    # nested-transaction errors, so give each test a private file-backed DB.
    engine = create_engine(
        URL.create("sqlite", database=str(tmp_path / "test.sqlite3")),
        connect_args={"check_same_thread": False},
    )
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="sqlite://",
        llm_provider="mock",
        dev_auth_token="test-token-value-for-suite",
        dev_user_id="test-user",
    )
    model = CalendarTestModel()
    app = create_app(settings, database_engine=engine, agent_model=model)
    with TestClient(app) as client:
        yield client, app, model
    engine.dispose()


@pytest.fixture
def auth_headers():
    return {"Authorization": "Bearer test-token-value-for-suite"}
