"""Run only against an explicitly configured isolated PostgreSQL test database."""

import os
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import pytest
from sqlalchemy import MetaData, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError

from aster_backend.models import GmailExecutionReservation


def _isolated_url():
    from dotenv import dotenv_values

    configured = dotenv_values(".env")
    application = configured.get("DATABASE_URL")
    if not application:
        pytest.fail("Cannot establish application database identity; refusing destructive tests")
    app = make_url(application)
    test = make_url(os.environ["ASTER_TEST_POSTGRES_URL"])
    if (
        not test.username
        or test.username == app.username
        or test.query.get("sslmode") != "verify-full"
    ):
        pytest.fail("Test database identity or TLS isolation check failed")
    return test


@pytest.mark.skipif(
    not os.getenv("ASTER_TEST_POSTGRES_URL"),
    reason="isolated PostgreSQL test database not configured",
)
def test_postgres_concurrent_reservation_allows_one_commit():
    url = _isolated_url()
    engine = create_engine(url)
    if engine.dialect.name != "postgresql":
        pytest.fail("ASTER_TEST_POSTGRES_URL must refer to an isolated PostgreSQL database")
    schema = "aster_test_" + uuid4().hex
    try:
        with engine.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            table = GmailExecutionReservation.__table__.to_metadata(MetaData(), schema=schema)
            table.create(connection)
        barrier = Barrier(2)

        def reserve(task):
            try:
                with engine.begin() as connection:
                    barrier.wait(timeout=10)
                    connection.execute(
                        table.insert(),
                        {
                            "id": task,
                            "user_id": "test-user",
                            "fingerprint": "same",
                            "task_id": task,
                        },
                    )
                return "reserved"
            except IntegrityError:
                return "duplicate"

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(reserve, ["task-one", "task-two"]))
        assert sorted(results) == ["duplicate", "reserved"]
        with engine.connect() as connection:
            assert (
                connection.scalar(
                    text(f'SELECT count(*) FROM "{schema}".gmail_execution_reservations')
                )
                == 1
            )
    finally:
        with engine.begin() as connection:
            connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        engine.dispose()


@pytest.mark.skipif(
    not os.getenv("ASTER_TEST_POSTGRES_URL"),
    reason="isolated PostgreSQL test database not configured",
)
def test_concurrent_approval_requests_send_once(monkeypatch):
    from datetime import UTC, datetime, timedelta

    from cryptography.fernet import Fernet
    from fastapi import Request
    from fastapi.testclient import TestClient
    from sqlalchemy.orm import sessionmaker
    from test_gmail_integration import FakeGmailProvider, GmailWorkflowModel

    from aster_backend.auth import Actor, require_actor
    from aster_backend.config import Settings
    from aster_backend.gmail import GMAIL_REQUIRED_SCOPES, GoogleGmailAdapter
    from aster_backend.google_calendar import encrypt_tokens
    from aster_backend.main import create_app
    from aster_backend.models import GoogleGmailConnectionRecord, UserPreferenceRecord

    engine = create_engine(_isolated_url(), pool_size=5)
    user = "test-concurrency-" + uuid4().hex
    key = Fernet.generate_key().decode()
    settings = Settings(
        _env_file=None,
        app_env="test",
        database_url="sqlite://",
        llm_provider="mock",
        gmail_send_enabled=True,
        oauth_token_encryption_key=key,
    )
    app = create_app(settings, database_engine=engine, agent_model=GmailWorkflowModel(send=True))

    def test_actor(request: Request):
        request.state.actor_id = user
        return Actor(user, frozenset({"agent:use"}))

    app.dependency_overrides[require_actor] = test_actor
    fake = FakeGmailProvider()
    monkeypatch.setattr(GoogleGmailAdapter, "_client", lambda self, user_id: fake)
    try:
        with sessionmaker(bind=engine)() as session:
            session.info["actor_id"] = user
            session.add(
                GoogleGmailConnectionRecord(
                    user_id=user,
                    granted_scopes=sorted(GMAIL_REQUIRED_SCOPES),
                    encrypted_tokens=encrypt_tokens(
                        key,
                        {
                            "access_token": "fake",
                            "expires_at": (datetime.now(UTC) + timedelta(hours=1)).isoformat(),
                        },
                    ),
                )
            )
            session.add(
                UserPreferenceRecord(
                    user_id=user, key="gmail_access_consent", value={"enabled": True}
                )
            )
            session.commit()
        client = TestClient(app)
        approvals = []
        for n in range(2):
            response = client.post(
                "/api/v1/agent/commands",
                json={
                    "command": "Prepare synthetic email",
                    "client_request_id": f"concurrent-test-{n}-{uuid4().hex}",
                },
            )
            assert response.status_code == 200
            approvals.append(response.json()["approval"]["approval_id"])
        barrier = Barrier(2)

        def approve(i):
            barrier.wait(timeout=20)
            return client.post(
                f"/api/v1/approvals/{approvals[i]}/decision",
                json={"decision": "approve", "idempotency_key": f"concurrent-decision-{i}"},
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(approve, range(2)))
        assert sorted(results) == [200, 409]
        assert fake.send_calls == 1
        duplicate_index = results.index(409)
        repeat = client.post(
            f"/api/v1/approvals/{approvals[duplicate_index]}/decision",
            json={
                "decision": "approve",
                "idempotency_key": "explicit-repeat-test",
                "confirm_repeat": True,
            },
        )
        assert repeat.status_code == 200
        assert repeat.json()["status"] == "completed"
        assert fake.send_calls == 2
    finally:
        with engine.begin() as connection:
            connection.execute(text("select set_config('app.is_admin','true',true)"))
            for table in (
                "gmail_execution_reservations",
                "task_events",
                "approvals",
                "tasks",
                "user_preferences",
                "google_gmail_connections",
            ):
                connection.execute(
                    text(f'DELETE FROM "{table}" WHERE user_id = :user'), {"user": user}
                )
        engine.dispose()
