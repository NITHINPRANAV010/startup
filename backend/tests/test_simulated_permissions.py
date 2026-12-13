from dataclasses import replace

from aster_backend.auth import Actor
from aster_backend.config import Settings
from aster_backend.orchestrator import tool_allowed
from aster_backend.tools import build_tool_registry


def test_simulation_is_explicit_and_limited_to_calendar_in_development():
    actor = Actor("user", frozenset({"agent:use"}))
    tools = build_tool_registry()
    disabled = Settings(_env_file=None, app_env="development")
    enabled = Settings(_env_file=None, app_env="development", enable_calendar_simulation=True)
    production = Settings(_env_file=None, app_env="production", enable_calendar_simulation=True)
    assert not tool_allowed(actor, tools["calendar_availability"], disabled)
    assert tool_allowed(actor, tools["calendar_availability"], enabled)
    assert tool_allowed(actor, tools["calendar_create_event"], enabled)
    assert not tool_allowed(actor, tools["calendar_availability"], production)
    assert not tool_allowed(actor, tools["email_draft"], enabled)
    assert not tool_allowed(
        actor, replace(tools["calendar_availability"], simulated=False), enabled
    )
    assert not tool_allowed(Actor("user", frozenset()), tools["calendar_availability"], enabled)
    assert tools["calendar_create_event"].requires_approval


def test_real_calendar_requires_explicit_permission():
    spec = replace(build_tool_registry()["calendar_create_event"], simulated=False)
    settings = Settings(_env_file=None, app_env="development", enable_calendar_simulation=True)
    assert not tool_allowed(Actor("user", frozenset({"agent:use"})), spec, settings)
    assert tool_allowed(Actor("user", frozenset({"agent:use", "calendar:write"})), spec, settings)


def test_authenticated_simulation_stops_for_approval_then_executes(api):
    from aster_backend.auth import require_actor

    client, app, _ = api
    app.state.settings.enable_calendar_simulation = True
    app.dependency_overrides[require_actor] = lambda: Actor(
        "simulation-user", frozenset({"agent:use"})
    )
    try:
        response = client.post(
            "/api/v1/agent/commands",
            json={
                "command": "Schedule a meeting tomorrow evening",
                "client_request_id": "simulated-user-command-001",
            },
        )
        assert response.status_code == 200
        task = response.json()
        assert task["status"] == "waiting_for_approval"
        assert task["result"] is None
        approved = client.post(
            f"/api/v1/approvals/{task['approval']['approval_id']}/decision",
            json={"decision": "approve", "idempotency_key": "simulation-approval-001"},
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "completed"
        assert approved.json()["result"]["verified"] is True
        assert approved.json()["result"]["simulated"] is True
    finally:
        app.dependency_overrides.clear()
