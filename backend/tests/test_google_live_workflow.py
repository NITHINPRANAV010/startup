from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet

from aster_backend.google_calendar import REQUIRED_SCOPES, CalendarProviderError, encrypt_tokens
from aster_backend.google_calendar_adapter import GoogleCalendarAdapter
from aster_backend.models import GoogleCalendarConnectionRecord


class FakeGoogle:
    def __init__(self):
        self.events = {}
        self.inserts = 0
        self.busy = []

    def free_busy(self, start, end):
        return self.busy

    def get_event(self, event_id):
        return self.events.get(event_id)

    def insert_event(self, payload):
        self.inserts += 1
        self.events[payload["id"]] = {**payload, "status": "confirmed"}


@pytest.fixture
def connected(api, monkeypatch):
    client, app, model = api
    model.mode = "live"
    key = Fernet.generate_key().decode()
    app.state.settings.oauth_token_encryption_key = key
    with app.state.session_factory() as session:
        session.add(
            GoogleCalendarConnectionRecord(
                user_id="test-user",
                granted_scopes=sorted(REQUIRED_SCOPES),
                encrypted_tokens=encrypt_tokens(
                    key,
                    {
                        "access_token": "fake",
                        "refresh_token": "fake",
                        "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
                    },
                ),
            )
        )
        session.commit()
    google = FakeGoogle()
    monkeypatch.setattr(GoogleCalendarAdapter, "_client", lambda self, user_id: google)
    return client, app, google


def test_real_workflow_requires_approval_and_verifies_readback(connected, auth_headers):
    client, _, google = connected
    task = client.post(
        "/api/v1/agent/commands",
        headers=auth_headers,
        json={
            "command": "Schedule a meeting tomorrow evening",
            "client_request_id": "google-real-task-001",
        },
    ).json()
    assert task["status"] == "waiting_for_approval"
    assert task["simulated"] is False
    assert google.inserts == 0
    approval = task["approval"]["approval_id"]
    payload = {"decision": "approve", "idempotency_key": "google-approval-001"}
    result = client.post(
        f"/api/v1/approvals/{approval}/decision", headers=auth_headers, json=payload
    )
    assert result.status_code == 200
    assert result.json()["status"] == "completed"
    assert result.json()["result"]["verified"] is True
    assert result.json()["result"]["simulated"] is False
    assert google.inserts == 1
    again = client.post(
        f"/api/v1/approvals/{approval}/decision", headers=auth_headers, json=payload
    )
    assert again.status_code == 200
    assert google.inserts == 1


def test_slot_rechecked_after_approval(connected, auth_headers):
    client, _, google = connected
    task = client.post(
        "/api/v1/agent/commands",
        headers=auth_headers,
        json={
            "command": "Schedule a meeting tomorrow evening",
            "client_request_id": "google-real-task-002",
        },
    ).json()
    params = task["approval"]["parameters"]
    google.busy = [{"start": params["start_at"], "end": params["end_at"]}]
    result = client.post(
        f"/api/v1/approvals/{task['approval']['approval_id']}/decision",
        headers=auth_headers,
        json={"decision": "approve", "idempotency_key": "google-approval-002"},
    )
    assert result.json()["status"] == "failed"
    assert result.json()["error_code"] == "calendar_slot_unavailable"
    assert google.inserts == 0


def test_google_provider_error_does_not_fall_back(connected, auth_headers, monkeypatch):
    client, _, google = connected

    def fail(start, end):
        raise CalendarProviderError("unavailable")

    monkeypatch.setattr(google, "free_busy", fail)
    task = client.post(
        "/api/v1/agent/commands",
        headers=auth_headers,
        json={
            "command": "Schedule a meeting tomorrow evening",
            "client_request_id": "google-real-task-003",
        },
    ).json()
    assert task["status"] == "failed"
    assert task["error_code"] == "calendar_integration_failed"
    assert google.inserts == 0


def test_expired_google_token_refreshes_without_discarding_refresh_token(api, monkeypatch):
    from aster_backend.google_calendar import decrypt_tokens

    _, app, _ = api
    key = Fernet.generate_key().decode()
    app.state.settings.oauth_token_encryption_key = key

    class OAuth:
        def __init__(self, *args):
            pass

        def refresh(self, token):
            assert token == "refresh-only"
            return {"access_token": "new-access", "expires_in": 3600}

    monkeypatch.setattr("aster_backend.google_calendar_adapter.GoogleOAuthClient", OAuth)
    with app.state.session_factory() as session:
        record = GoogleCalendarConnectionRecord(
            user_id="refresh-user",
            granted_scopes=sorted(REQUIRED_SCOPES),
            encrypted_tokens=encrypt_tokens(
                key,
                {
                    "access_token": "old",
                    "refresh_token": "refresh-only",
                    "expires_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
                },
            ),
        )
        session.add(record)
        session.commit()
        GoogleCalendarAdapter(session, app.state.settings)._client("refresh-user")
        stored = decrypt_tokens(
            key, session.get(GoogleCalendarConnectionRecord, "refresh-user").encrypted_tokens
        )
        assert stored["access_token"] == "new-access"
        assert stored["refresh_token"] == "refresh-only"


def test_google_calendar_rejects_wrong_timezone_offset():
    from pydantic import ValidationError

    from aster_backend.tools import CalendarEventInput

    with pytest.raises(ValidationError):
        CalendarEventInput(
            title="Meeting",
            start_at="2026-12-14T18:00:00+00:00",
            end_at="2026-12-14T18:30:00+00:00",
            timezone="Asia/Kolkata",
        )


def test_readback_mismatch_never_claims_success(connected, auth_headers, monkeypatch):
    client, _, google = connected
    task = client.post(
        "/api/v1/agent/commands",
        headers=auth_headers,
        json={
            "command": "Schedule a meeting tomorrow evening",
            "client_request_id": "google-real-task-004",
        },
    ).json()
    original = google.insert_event

    def insert_mismatched(payload):
        original(payload)
        google.events[payload["id"]]["summary"] = "Different title"

    monkeypatch.setattr(google, "insert_event", insert_mismatched)
    result = client.post(
        f"/api/v1/approvals/{task['approval']['approval_id']}/decision",
        headers=auth_headers,
        json={"decision": "approve", "idempotency_key": "google-approval-004"},
    ).json()
    assert result["status"] == "outcome_unknown"
    assert result["error_code"] == "execution_outcome_unknown"
    assert google.inserts == 1


def test_revoked_refresh_fails_without_simulation(api, monkeypatch):
    _, app, _ = api
    key = Fernet.generate_key().decode()
    app.state.settings.oauth_token_encryption_key = key

    class OAuth:
        def __init__(self, *args):
            pass

        def refresh(self, token):
            raise CalendarProviderError("google_token_request_failed")

    monkeypatch.setattr("aster_backend.google_calendar_adapter.GoogleOAuthClient", OAuth)
    with app.state.session_factory() as session:
        session.add(
            GoogleCalendarConnectionRecord(
                user_id="revoked-user",
                granted_scopes=sorted(REQUIRED_SCOPES),
                encrypted_tokens=encrypt_tokens(
                    key,
                    {
                        "access_token": "old",
                        "refresh_token": "revoked",
                        "expires_at": (datetime.now(UTC) - timedelta(hours=1)).isoformat(),
                    },
                ),
            )
        )
        session.commit()
        with pytest.raises(CalendarProviderError, match="google_token_request_failed"):
            GoogleCalendarAdapter(session, app.state.settings)._client("revoked-user")


def test_disconnected_real_approval_cannot_switch_to_simulation(connected, auth_headers):
    client, app, google = connected
    task = client.post(
        "/api/v1/agent/commands",
        headers=auth_headers,
        json={
            "command": "Schedule a meeting tomorrow evening",
            "client_request_id": "google-real-task-005",
        },
    ).json()
    assert task["status"] == "waiting_for_approval"
    with app.state.session_factory() as session:
        session.delete(session.get(GoogleCalendarConnectionRecord, "test-user"))
        session.commit()
    result = client.post(
        f"/api/v1/approvals/{task['approval']['approval_id']}/decision",
        headers=auth_headers,
        json={"decision": "approve", "idempotency_key": "google-approval-005"},
    )
    assert result.status_code == 409
    assert result.json()["detail"]["code"] == "integration_mode_changed"
    assert google.inserts == 0


def test_reexecution_reconciles_same_google_event_id_without_duplicate(connected):
    from aster_backend.tools import CalendarEventInput, ToolContext

    client, app, google = connected
    task = client.post(
        "/api/v1/agent/commands",
        headers={"Authorization": "Bearer test-token-value-for-suite"},
        json={
            "command": "Schedule a meeting tomorrow evening",
            "client_request_id": "google-real-task-006",
        },
    ).json()
    params = task["approval"]["parameters"]
    values = CalendarEventInput.model_validate(params)
    evidence = {
        "simulated": False,
        "timezone": values.timezone,
        "available_slots": [
            {"start_at": values.start_at.isoformat(), "end_at": values.end_at.isoformat()}
        ],
    }
    context = ToolContext("test-user", task["task_id"], {"calendar_availability": evidence})
    with app.state.session_factory() as session:
        adapter = GoogleCalendarAdapter(session, app.state.settings)
        first = adapter.create_event(values, context)
        second = adapter.create_event(values, context)
    assert first["event_id"] == second["event_id"]
    assert first["google_verified"] is True and second["google_verified"] is True
    assert google.inserts == 1
