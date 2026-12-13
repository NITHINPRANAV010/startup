from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException

from aster_backend.auth import _verify_supabase_token, authenticate_token
from aster_backend.config import Settings
from aster_backend.db import _set_postgres_user_context


def test_hs256_supabase_token_is_checked_by_auth_user_endpoint(monkeypatch):
    captured = {}

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"id": "supabase-user-123", "app_metadata": {}}

    def fake_get(url, *, headers, timeout):
        captured.update(url=url, headers=headers, timeout=timeout)
        return Response()

    monkeypatch.setattr("aster_backend.auth.httpx.get", fake_get)
    settings = Settings(
        _env_file=None,
        app_env="production",
        supabase_url="https://project.supabase.co",
        supabase_publishable_key="sb_publishable_example",
    )
    token = jwt.encode(
        {"sub": "ignored-local-claim", "exp": datetime.now(UTC) + timedelta(minutes=5)},
        "test-signing-secret-value-at-least-32-bytes-long",
        algorithm="HS256",
    )

    actor = _verify_supabase_token(token, settings)

    assert actor.user_id == "supabase-user-123"
    assert captured["url"] == "https://project.supabase.co/auth/v1/user"
    assert captured["headers"]["apikey"] == "sb_publishable_example"
    assert captured["headers"]["Authorization"] == f"Bearer {token}"


def test_development_token_is_not_accepted_in_production():
    settings = Settings(
        _env_file=None,
        app_env="production",
        dev_auth_token="local-only-token",
    )

    with pytest.raises(HTTPException) as error:
        authenticate_token("local-only-token", settings)

    assert error.value.status_code == 503


def test_postgres_request_context_switches_to_rls_role_and_user():
    class Connection:
        dialect = type("Dialect", (), {"name": "postgresql"})()

        def __init__(self):
            self.statements = []

        def execute(self, statement, parameters=None):
            self.statements.append((str(statement), parameters))

    connection = Connection()
    session = type("Session", (), {"info": {"actor_id": "user-42"}})()

    _set_postgres_user_context(session, None, connection)

    assert "SET LOCAL ROLE aster_app" in connection.statements[0][0]
    assert "app.user_id" in connection.statements[1][0]
    assert connection.statements[1][1] == {"actor_id": "user-42"}
