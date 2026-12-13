from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.pool import StaticPool

from aster_backend.agent import DemoFunctionCallingModel, ModelTurn
from aster_backend.config import Settings
from aster_backend.db import run_migrations
from aster_backend.main import create_app


class TokenUsageModel:
    mode = "live"

    def next_turn(self, command, tools, observations):
        return ModelTurn(
            "Please clarify the meeting title.", [], input_tokens=100, output_tokens=20
        )


def _settings(*, user_id: str, token: str, database_url: str = "sqlite://") -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        database_url=database_url,
        llm_provider="mock",
        dev_auth_token=token,
        dev_user_id=user_id,
    )


def test_user_preferences_are_persisted_and_isolated():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    first_app = create_app(
        _settings(user_id="user-one", token="first-test-token"), database_engine=engine
    )
    second_app = create_app(
        _settings(user_id="user-two", token="second-test-token"), database_engine=engine
    )

    with TestClient(first_app) as first, TestClient(second_app) as second:
        headers_one = {"Authorization": "Bearer first-test-token"}
        headers_two = {"Authorization": "Bearer second-test-token"}
        assert first.get("/api/v1/preferences", headers=headers_one).json() == {"theme": "system"}
        saved = first.put("/api/v1/preferences", headers=headers_one, json={"theme": "dark"})
        assert saved.json() == {"theme": "dark"}
        assert second.get("/api/v1/preferences", headers=headers_two).json() == {"theme": "system"}


def test_task_token_usage_and_estimated_cost_are_persisted():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    settings = _settings(user_id="usage-user", token="usage-test-token").model_copy(
        update={
            "gemini_input_usd_per_million_tokens": 100,
            "gemini_output_usd_per_million_tokens": 200,
        }
    )
    app = create_app(settings, database_engine=engine, agent_model=TokenUsageModel())
    headers = {"Authorization": "Bearer usage-test-token"}

    with TestClient(app) as client:
        response = client.post(
            "/api/v1/agent/commands",
            headers=headers,
            json={
                "command": "Schedule a meeting",
                "client_request_id": "usage-request-001",
            },
        )
        assert response.status_code == 200
        task = response.json()
        assert task["input_tokens"] == 100
        assert task["output_tokens"] == 20
        assert task["estimated_cost_usd"] == 0.014
        restored = client.get(f"/api/v1/tasks/{task['task_id']}", headers=headers).json()
        assert restored["estimated_cost_usd"] == 0.014


def test_migration_persists_tasks_approvals_events_across_restart(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'persist.db').as_posix()}"
    first_engine = create_engine(database_url)
    first_app = create_app(
        _settings(user_id="persist-user", token="persist-token", database_url=database_url),
        database_engine=first_engine,
        agent_model=DemoFunctionCallingModel(),
    )
    headers = {"Authorization": "Bearer persist-token"}
    with TestClient(first_app) as first:
        first.put("/api/v1/preferences", headers=headers, json={"theme": "light"})
        response = first.post(
            "/api/v1/agent/commands",
            headers=headers,
            json={"command": "Schedule my project meeting", "client_request_id": "persist-0001"},
        )
        assert response.status_code == 200
        task_before_restart = response.json()
        assert task_before_restart["status"] == "waiting_for_approval"
    first_engine.dispose()

    second_engine = create_engine(database_url)
    second_app = create_app(
        _settings(user_id="persist-user", token="persist-token", database_url=database_url),
        database_engine=second_engine,
        agent_model=DemoFunctionCallingModel(),
    )
    with TestClient(second_app) as second:
        assert second.get("/api/v1/preferences", headers=headers).json() == {"theme": "light"}
        task_id = task_before_restart["task_id"]
        restored = second.get(f"/api/v1/tasks/{task_id}", headers=headers).json()
        assert restored["status"] == "waiting_for_approval"
        assert restored["approval"]["approval_id"] == task_before_restart["approval"]["approval_id"]
        assert any(
            item["task_id"] == task_id
            for item in second.get("/api/v1/approvals", headers=headers).json()["items"]
        )
        completed = second.post(
            f"/api/v1/approvals/{restored['approval']['approval_id']}/decision",
            headers=headers,
            json={"decision": "approve", "idempotency_key": "persist-approval-key"},
        ).json()
        assert completed["status"] == "completed"
        events = second.get("/api/v1/events", headers=headers).json()["items"]
        task_events = [event["type"] for event in events if event["task_id"] == task_id]
        assert "approval.required" in task_events
        assert "task.completed" in task_events
    second_engine.dispose()


def test_migration_upgrades_existing_milestone3_tasks_table():
    engine = create_engine("sqlite://")
    with engine.begin() as connection:
        connection.execute(
            text(
                """CREATE TABLE tasks (
                    id VARCHAR(36) PRIMARY KEY,
                    user_id VARCHAR(128) NOT NULL,
                    client_request_id VARCHAR(128) NOT NULL,
                    command TEXT NOT NULL,
                    status VARCHAR(32) NOT NULL,
                    sequence INTEGER NOT NULL DEFAULT 0,
                    summary TEXT,
                    plan JSON,
                    selected_tools JSON,
                    result JSON,
                    error_code VARCHAR(80),
                    simulated BOOLEAN NOT NULL DEFAULT 0,
                    cancellation_requested BOOLEAN NOT NULL DEFAULT 0,
                    created_at DATETIME NOT NULL,
                    updated_at DATETIME NOT NULL
                )"""
            )
        )

    run_migrations(engine)

    columns = {column["name"] for column in inspect(engine).get_columns("tasks")}
    assert {"input_tokens", "output_tokens", "estimated_cost_usd"}.issubset(columns)
    assert "user_preferences" in inspect(engine).get_table_names()
    engine.dispose()
