from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from aster_backend.config import Settings
from aster_backend.main import create_app


def test_shipped_demo_planner_completes_simulated_calendar_flow():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    app = create_app(
        Settings(
            _env_file=None,
            app_env="test",
            database_url="sqlite://",
            llm_provider="mock",
            dev_auth_token="demo-test-token",
        ),
        database_engine=engine,
    )
    headers = {"Authorization": "Bearer demo-test-token"}

    with TestClient(app) as client:
        planned = client.post(
            "/api/v1/agent/commands",
            headers=headers,
            json={
                "command": "Check tomorrow evening and schedule a project meeting",
                "client_request_id": "demo-integration-request",
            },
        )
        assert planned.status_code == 200
        task = planned.json()
        assert task["status"] == "waiting_for_approval"
        assert task["simulated"] is True
        assert task["selected_tools"] == [
            "calendar_availability",
            "calendar_create_event",
        ]
        assert task["approval"]["parameters"]["title"] == "Sample meeting"

        completed = client.post(
            f"/api/v1/approvals/{task['approval']['approval_id']}/decision",
            headers=headers,
            json={"decision": "approve", "idempotency_key": "demo-approval"},
        )
        assert completed.status_code == 200
        assert completed.json()["status"] == "completed"
        assert completed.json()["result"]["simulated"] is True
        assert completed.json()["result"]["verified"] is True

        history = client.get("/api/v1/tasks", headers=headers).json()["items"]
        assert any(item["task_id"] == task["task_id"] for item in history)
        events = client.get("/api/v1/events", headers=headers).json()["items"]
        types = [event["type"] for event in events if event["task_id"] == task["task_id"]]
        assert "approval.required" in types
        assert "task.verifying" in types
        assert "task.completed" in types
