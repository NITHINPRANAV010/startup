from urllib.parse import parse_qs, urlsplit

from cryptography.fernet import Fernet

from aster_backend.google_calendar import REQUIRED_SCOPES
from aster_backend.models import GoogleCalendarConnectionRecord


class FakeOAuth:
    def authorization_url(self, state, challenge):
        return f"https://accounts.google.com/?state={state}&challenge={challenge}"

    def exchange_code(self, code, verifier):
        assert code == "sample-code"
        assert verifier
        return {
            "access_token": "sample-access",
            "refresh_token": "sample-refresh",
            "scope": " ".join(REQUIRED_SCOPES),
        }

    def revoke(self, token):
        assert token == "sample-refresh"


def test_connect_state_is_single_use_and_tokens_encrypted(api, auth_headers, monkeypatch):
    client, app, _ = api
    app.state.settings.oauth_token_encryption_key = Fernet.generate_key().decode()
    monkeypatch.setattr("aster_backend.google_oauth_api.oauth_client", lambda settings: FakeOAuth())
    start = client.post("/api/v1/integrations/google/authorize", headers=auth_headers)
    assert start.status_code == 200
    state = parse_qs(urlsplit(start.json()["authorization_url"]).query)["state"][0]
    callback = client.get(
        "/api/v1/integrations/google/callback", params={"state": state, "code": "sample-code"}
    )
    assert callback.status_code == 200
    assert (
        client.get(
            "/api/v1/integrations/google/callback", params={"state": state, "code": "sample-code"}
        ).status_code
        == 400
    )
    status = client.get("/api/v1/integrations/google/status", headers=auth_headers)
    assert status.json()["connected"] is True
    with app.state.session_factory() as session:
        record = session.get(GoogleCalendarConnectionRecord, "test-user")
        assert b"sample-refresh" not in record.encrypted_tokens
    assert (
        client.post("/api/v1/integrations/google/disconnect", headers=auth_headers).status_code
        == 200
    )
    assert (
        client.get("/api/v1/integrations/google/status", headers=auth_headers).json()["connected"]
        is False
    )


def test_authorize_requires_authentication(api):
    client, _, _ = api
    assert client.post("/api/v1/integrations/google/authorize").status_code == 401


def test_oauth_expired_state_cannot_be_used(api, auth_headers, monkeypatch):
    from datetime import UTC, datetime, timedelta

    from sqlalchemy import select

    from aster_backend.models import GoogleOAuthStateRecord

    client, app, _ = api
    app.state.settings.oauth_token_encryption_key = Fernet.generate_key().decode()
    monkeypatch.setattr("aster_backend.google_oauth_api.oauth_client", lambda settings: FakeOAuth())
    start = client.post("/api/v1/integrations/google/authorize", headers=auth_headers)
    state = parse_qs(urlsplit(start.json()["authorization_url"]).query)["state"][0]
    with app.state.session_factory() as session:
        pending = session.scalar(select(GoogleOAuthStateRecord))
        pending.expires_at = datetime.now(UTC) - timedelta(seconds=1)
        session.commit()
    assert (
        client.get(
            "/api/v1/integrations/google/callback", params={"state": state, "code": "sample-code"}
        ).status_code
        == 400
    )
    assert (
        client.get("/api/v1/integrations/google/status", headers=auth_headers).json()["connected"]
        is False
    )


def test_oauth_rejects_partial_scope_without_storing_connection(api, auth_headers, monkeypatch):
    class PartialOAuth(FakeOAuth):
        def exchange_code(self, code, verifier):
            return {
                "access_token": "fake",
                "refresh_token": "fake",
                "scope": "https://www.googleapis.com/auth/calendar.freebusy",
            }

    client, app, _ = api
    app.state.settings.oauth_token_encryption_key = Fernet.generate_key().decode()
    monkeypatch.setattr(
        "aster_backend.google_oauth_api.oauth_client", lambda settings: PartialOAuth()
    )
    start = client.post("/api/v1/integrations/google/authorize", headers=auth_headers)
    state = parse_qs(urlsplit(start.json()["authorization_url"]).query)["state"][0]
    assert (
        client.get(
            "/api/v1/integrations/google/callback", params={"state": state, "code": "sample-code"}
        ).status_code
        == 400
    )
    assert (
        client.get("/api/v1/integrations/google/status", headers=auth_headers).json()["connected"]
        is False
    )


def test_connection_status_is_user_scoped(api, auth_headers, monkeypatch):
    from aster_backend.auth import Actor, require_actor

    client, app, _ = api
    app.state.settings.oauth_token_encryption_key = Fernet.generate_key().decode()
    monkeypatch.setattr("aster_backend.google_oauth_api.oauth_client", lambda settings: FakeOAuth())
    state = parse_qs(
        urlsplit(
            client.post("/api/v1/integrations/google/authorize", headers=auth_headers).json()[
                "authorization_url"
            ]
        ).query
    )["state"][0]
    assert (
        client.get(
            "/api/v1/integrations/google/callback", params={"state": state, "code": "sample-code"}
        ).status_code
        == 200
    )
    app.dependency_overrides[require_actor] = lambda: Actor("other-user", frozenset({"agent:use"}))
    try:
        assert (
            client.get("/api/v1/integrations/google/status", headers=auth_headers).json()[
                "connected"
            ]
            is False
        )
    finally:
        app.dependency_overrides.clear()


def test_callback_errors_do_not_cache_or_expose_state(api):
    client, app, _ = api
    app.state.settings.google_oauth_client_id = "test-client"
    app.state.settings.google_oauth_client_secret = "test-secret"
    app.state.settings.google_oauth_redirect_uri = (
        "http://localhost:8000/api/v1/integrations/google/callback"
    )
    app.state.settings.oauth_token_encryption_key = Fernet.generate_key().decode()
    response = client.get("/api/v1/integrations/google/callback", params={"state": "unknown-state"})
    assert response.status_code == 400
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "unknown-state" not in response.text


def test_callback_access_log_filter_omits_oauth_query():
    import logging

    from aster_backend.logging_config import OAuthCallbackAccessFilter

    record = logging.LogRecord(
        "uvicorn.access",
        logging.INFO,
        "",
        0,
        "GET /api/v1/integrations/google/callback?code=private-code",
        (),
        None,
    )
    assert OAuthCallbackAccessFilter().filter(record) is False
