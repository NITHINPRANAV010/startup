import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from pathlib import Path
from threading import Barrier
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select

from aster_backend.agent import ModelTurn, ProposedToolCall
from aster_backend.google_calendar import decrypt_tokens
from aster_backend.models import (
    ApprovalRecord,
    BrowserSavedSessionRecord,
    MovieBookingReservationRecord,
    MovieSeatClaimRecord,
    TaskEventRecord,
    TaskRecord,
    utc_now,
)
from aster_backend.movie_booking import reserve_booking, verify_confirmation
from aster_backend.orchestrator import append_event


class MovieWorkflowModel:
    mode = "live"

    def __init__(self, *, movie_name="The Paper Kingdom", showtime="18:30"):
        self.seen = []
        self.movie_name = movie_name
        self.showtime = showtime

    def next_turn(self, command, tools, observations):
        names = {tool["name"] for tool in tools}
        last = observations[-1]["result"] if observations else None
        self.seen.append(
            (
                "controlled_movie_booking" in names,
                (
                    last.get("path"),
                    last.get("text", "")[:120],
                    [
                        item["label"]
                        for item in last.get("targets", [])
                        if any(
                            tag in item["label"] for tag in ("18:30", "A1", "A2", "Review booking")
                        )
                    ],
                )
                if last
                else None,
            )
        )
        if "controlled_movie_booking" in names:
            if not observations:
                return ModelTurn(
                    "Searching the controlled movie site.",
                    [ProposedToolCall("controlled_movie_booking", {"objective": command})],
                )
            prepared = next(
                item["result"]
                for item in observations
                if item["tool"] == "controlled_movie_booking"
            )
            return ModelTurn(
                "Review this exact synthetic booking.",
                [
                    ProposedToolCall(
                        "movie_booking_confirm", {"booking_ref": prepared["booking_ref"]}
                    )
                ],
            )

        page = observations[-1]["result"]
        path = page["path"]
        targets = page["targets"]
        if path == "/":
            return ModelTurn("", [ProposedToolCall("browser_open", {"path": "/movies"})])
        if path == "/movies" and "Choose a movie" in page["text"]:
            target = next(x for x in targets if x["label"] == f"Select {self.movie_name}")
            return ModelTurn("", [ProposedToolCall("browser_click", {"target_id": target["id"]})])
        if "Available showtimes" in page["text"]:
            target = next(x for x in targets if x["label"].startswith(self.showtime))
            return ModelTurn("", [ProposedToolCall("browser_click", {"target_id": target["id"]})])
        if "Select seats" in page["text"]:
            selected = [
                x for x in targets if x["label"].startswith(("A1 available", "A2 available"))
            ]
            if sum(x.get("selected", False) for x in selected) >= 2:
                target = next(x for x in targets if x["label"] == "Review booking")
                return ModelTurn(
                    "", [ProposedToolCall("browser_click", {"target_id": target["id"]})]
                )
            candidate = next(
                x
                for x in selected
                if not x.get("selected", False)
                and x["label"].startswith(
                    "A1" if not any(y.get("selected", False) for y in selected) else "A2"
                )
            )
            return ModelTurn(
                "", [ProposedToolCall("browser_click", {"target_id": candidate["id"]})]
            )
        if "Booking summary" in page["text"]:
            return ModelTurn("", [ProposedToolCall("browser_prepare_booking", {})])
        raise AssertionError(f"Unexpected fixture state: {path} {page['text'][:100]}")


@pytest.fixture
def movie_api(api, monkeypatch):
    _, original_app, _ = api
    monkeypatch.setenv(
        "PLAYWRIGHT_BROWSERS_PATH",
        str(__import__("pathlib").Path(__file__).parents[1] / "data" / "playwright-browsers"),
    )
    from aster_backend.main import create_app

    database_path = Path(__file__).parents[1] / ".pytest_cache" / f"movie-{uuid4()}.sqlite3"
    engine = create_engine(
        f"sqlite:///{database_path.as_posix()}", connect_args={"check_same_thread": False}
    )
    app = create_app(
        original_app.state.settings,
        database_engine=engine,
        agent_model=MovieWorkflowModel(),
    )
    app.state.settings.enable_controlled_browser = True
    app.state.settings.oauth_token_encryption_key = Fernet.generate_key().decode()
    # Existing workflow assertions start from an explicitly test-only authenticated
    # fixture context. Separate tests exercise the real private takeover flow.
    app.state.browser_test_storage_state = {
        "cookies": [],
        "origins": [
            {
                "origin": "https://aster-test.invalid",
                "localStorage": [{"name": "aster_fixture_auth", "value": "true"}],
            }
        ],
    }
    try:
        with TestClient(app) as client:
            yield client, app
    finally:
        engine.dispose()
        database_path.unlink(missing_ok=True)


def _submit(client, headers, request_id="movie-task-request-001"):
    return client.post(
        "/api/v1/agent/commands",
        headers=headers,
        json={
            "command": (
                "Find two movie tickets for tomorrow evening under ₹600, select adjacent seats "
                "and prepare the booking for my approval."
            ),
            "client_request_id": request_id,
        },
    )


def test_movie_site_dynamic_browser_observes_and_prepares_exact_details(movie_api, auth_headers):
    client, app = movie_api
    task = _submit(client, auth_headers).json()
    assert task["status"] == "waiting_for_approval", app.state.agent_model.seen[-3:]
    assert task["approval"]["action"] == "movie_booking_confirm"
    details = task["approval"]["parameters"]
    assert details["movie_name"] == "The Paper Kingdom"
    assert details["ticket_count"] == 2
    assert details["total_price"] <= 600
    assert details["seats"] in (["A1", "A2"], ["A2", "A3"])
    assert "no real booking or payment" in details["exact_action"].lower()
    with app.state.session_factory() as session:
        events = session.scalars(
            select(TaskEventRecord).where(TaskEventRecord.task_id == task["task_id"])
        ).all()
        assert any(event.event_type == "browser.screenshot_captured" for event in events)
        assert any(
            event.event_type == "browser.page_observed" and event.data.get("path") == "/movies"
            for event in events
        )


def test_movie_authentication_handoff_is_private_and_resumes_same_task(movie_api, auth_headers):
    client, app = movie_api
    first_model = app.state.agent_model
    del app.state.browser_test_storage_state
    with ThreadPoolExecutor(max_workers=1) as executor:
        pending = executor.submit(_submit, client, auth_headers, "movie-private-handoff-0001")
        task_id = None
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            with app.state.session_factory() as session:
                task = session.scalar(
                    select(TaskRecord).where(
                        TaskRecord.client_request_id == "movie-private-handoff-0001"
                    )
                )
                if task and task.browser_control_mode == "takeover_required":
                    task_id = task.id
                    break
            if pending.done():
                pending.result()
            time.sleep(0.1)
        assert task_id is not None, "the booking should pause at the synthetic sign-in page"

        required = client.get(f"/api/v1/tasks/{task_id}", headers=auth_headers).json()
        assert required["status"] == "waiting_for_input"
        assert required["browser_intervention_reason"] == "login_required"
        assert required["browser_control_mode"] == "takeover_required"

        taken = client.post(
            f"/api/v1/tasks/{task_id}/browser-control",
            headers=auth_headers,
            json={"action": "take_control"},
        )
        assert taken.status_code == 200
        deadline = time.monotonic() + 5
        frame = None
        while time.monotonic() < deadline:
            frame_response = client.get(
                f"/api/v1/tasks/{task_id}/browser-private-frame", headers=auth_headers
            )
            if frame_response.status_code == 200:
                frame = frame_response
                break
            time.sleep(0.05)
        assert frame is not None
        assert frame.headers["cache-control"] == "private, no-store"
        assert frame.content.startswith(b"\xff\xd8")

        def send(payload):
            response = client.post(
                f"/api/v1/tasks/{task_id}/browser-input",
                headers=auth_headers,
                json=payload,
            )
            assert response.status_code == 200, response.text

        send({"action": "text", "text": "demo@aster.test"})
        send({"action": "key", "key": "Tab"})
        send({"action": "text", "text": "incorrect-password"})
        send({"action": "key", "key": "Tab"})
        send({"action": "key", "key": "Enter"})
        resumed = client.post(
            f"/api/v1/tasks/{task_id}/browser-control",
            headers=auth_headers,
            json={"action": "resume", "save_session": False},
        )
        assert resumed.status_code == 200

        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            task_snapshot = client.get(f"/api/v1/tasks/{task_id}", headers=auth_headers).json()
            if task_snapshot["browser_control_mode"] == "takeover_required":
                break
            time.sleep(0.1)
        assert task_snapshot["browser_intervention_reason"] == "login_required"
        wrong_password_takeover = client.post(
            f"/api/v1/tasks/{task_id}/browser-control",
            headers=auth_headers,
            json={"action": "take_control"},
        )
        takeover_snapshot = client.get(f"/api/v1/tasks/{task_id}", headers=auth_headers).json()
        try:
            takeover_memory_state = app.state.browser_handoffs.state("test-user", task_id)
        except KeyError as error:
            takeover_memory_state = {"error": str(error)}
        if wrong_password_takeover.status_code != 200:
            client.post(f"/api/v1/tasks/{task_id}/cancel", headers=auth_headers)
            pending.result(timeout=10)
        assert wrong_password_takeover.status_code == 200, {
            "task": takeover_snapshot,
            "handoff": takeover_memory_state,
            "control": wrong_password_takeover.json(),
        }
        send({"action": "key", "key": "Control+A"})
        send({"action": "text", "text": "aster-demo-6d"})
        send({"action": "key", "key": "Tab"})
        send({"action": "key", "key": "Enter"})
        resumed = client.post(
            f"/api/v1/tasks/{task_id}/browser-control",
            headers=auth_headers,
            json={"action": "resume", "save_session": True},
        )
        assert resumed.status_code == 200

        completed = pending.result(timeout=60).json()
        assert completed["task_id"] == task_id
        assert completed["status"] == "waiting_for_approval"
        assert completed["approval"]["action"] == "movie_booking_confirm"
        assert completed["browser_control_mode"] == "closed"
        with app.state.session_factory() as session:
            events = session.scalars(
                select(TaskEventRecord)
                .where(TaskEventRecord.task_id == task_id)
                .order_by(TaskEventRecord.sequence)
            ).all()
            serialized_events = " ".join(str(event.data) for event in events)
            assert "demo@aster.test" not in serialized_events
            assert "aster-demo-6d" not in serialized_events
            assert sum(event.event_type == "browser.intervention_required" for event in events) >= 2
            for index, event in enumerate(events):
                if event.event_type == "browser.intervention_required":
                    assert index > 0
                    assert events[index - 1].event_type in {
                        "browser.action_completed",
                        "browser.user_action",
                    }
            assert any(event.event_type == "browser.user_action" for event in events)
            assert any(event.event_type == "browser.agent_resumed" for event in events)
            assert all(
                not (
                    event.event_type == "browser.screenshot_captured"
                    and event.data.get("path") == "/movies/login"
                )
                for event in events
            )
            saved = session.scalar(
                select(BrowserSavedSessionRecord).where(
                    BrowserSavedSessionRecord.user_id == "test-user",
                    BrowserSavedSessionRecord.site == "aster-cinema",
                )
            )
            assert saved is not None
            assert b"aster-demo-6d" not in saved.encrypted_state
            assert b"true" not in saved.encrypted_state
            restored_state = decrypt_tokens(
                app.state.settings.oauth_token_encryption_key, saved.encrypted_state
            )
            assert restored_state["origins"][0]["localStorage"] == [
                {"name": "aster_fixture_auth", "value": "true"}
            ]
        model_observations = repr(first_model.seen)
        assert "demo@aster.test" not in model_observations
        assert "aster-demo-6d" not in model_observations
        approved = client.post(
            f"/api/v1/approvals/{completed['approval']['approval_id']}/decision",
            headers=auth_headers,
            json={
                "decision": "approve",
                "idempotency_key": "movie-private-handoff-approve-0001",
            },
        ).json()
        assert approved["status"] == "completed"
        assert approved["result"]["verified"] is True
        assert approved["result"]["simulated"] is True
        assert approved["result"]["output"]["confirmation"]["details"]["total_price"] <= 600

        # Saved state is never applied to another task until the user selects it.
        app.state.agent_model = MovieWorkflowModel(movie_name="Moonlit Monsoon", showtime="19:15")
        with app.state.session_factory() as session:
            saved_id = session.scalar(
                select(BrowserSavedSessionRecord.id).where(
                    BrowserSavedSessionRecord.user_id == "test-user"
                )
            )
        with ThreadPoolExecutor(max_workers=1) as second_executor:
            second = second_executor.submit(
                _submit, client, auth_headers, "movie-saved-session-use-0001"
            )
            second_task_id = None
            deadline = time.monotonic() + 25
            while time.monotonic() < deadline:
                with app.state.session_factory() as session:
                    task = session.scalar(
                        select(TaskRecord).where(
                            TaskRecord.client_request_id == "movie-saved-session-use-0001"
                        )
                    )
                    if task and task.browser_control_mode == "takeover_required":
                        second_task_id = task.id
                        break
                if second.done():
                    second.result()
                time.sleep(0.1)
            assert second_task_id is not None
            assert (
                client.get(f"/api/v1/tasks/{second_task_id}", headers=auth_headers).json()[
                    "browser_intervention_reason"
                ]
                == "login_required"
            )
            assert (
                client.post(
                    f"/api/v1/tasks/{second_task_id}/browser-control",
                    headers=auth_headers,
                    json={"action": "take_control"},
                ).status_code
                == 200
            )
            used = client.post(
                f"/api/v1/tasks/{second_task_id}/browser-saved-session",
                headers=auth_headers,
                json={"session_id": saved_id},
            )
            assert used.status_code == 200
            resumed = client.post(
                f"/api/v1/tasks/{second_task_id}/browser-control",
                headers=auth_headers,
                json={"action": "resume", "save_session": False},
            )
            assert resumed.status_code == 200
            second_result = second.result(timeout=60).json()
            assert second_result["status"] == "waiting_for_approval"
            assert second_result["approval"]["parameters"]["movie_name"] == "Moonlit Monsoon"
            rejected = client.post(
                f"/api/v1/approvals/{second_result['approval']['approval_id']}/decision",
                headers=auth_headers,
                json={
                    "decision": "reject",
                    "idempotency_key": "movie-saved-session-reject-0001",
                },
            ).json()
            assert rejected["status"] == "rejected"

        from aster_backend.auth import Actor, require_actor

        app.dependency_overrides[require_actor] = lambda: Actor(
            "another-user", frozenset({"agent:use"})
        )
        try:
            assert (
                client.get("/api/v1/browser-sessions", headers=auth_headers).json()["items"] == []
            )
            assert (
                client.delete(
                    f"/api/v1/browser-sessions/{saved_id}", headers=auth_headers
                ).status_code
                == 404
            )
        finally:
            app.dependency_overrides.clear()


def test_concurrent_browser_control_and_worker_events_get_unique_sequences(movie_api, auth_headers):
    client, app = movie_api
    task = _submit(client, auth_headers, "movie-event-sequence-race-0001").json()
    barrier = Barrier(2)

    def write_event(event_type):
        with app.state.session_factory() as session:
            row = session.get(TaskRecord, task["task_id"])
            assert row is not None
            barrier.wait(timeout=5)
            event = append_event(session, row, event_type, {"source": event_type})
            return event.sequence

    with ThreadPoolExecutor(max_workers=2) as executor:
        sequences = list(
            executor.map(
                write_event,
                ("browser.user_action", "browser.page_observed"),
            )
        )

    assert sorted(sequences) == [task["sequence"] + 1, task["sequence"] + 2]
    with app.state.session_factory() as session:
        row = session.get(TaskRecord, task["task_id"])
        events = session.scalars(
            select(TaskEventRecord)
            .where(TaskEventRecord.task_id == task["task_id"])
            .order_by(TaskEventRecord.sequence)
        ).all()
        assert row.sequence == max(sequences)
        assert len({event.sequence for event in events}) == len(events)


def test_cancellation_during_private_takeover_closes_without_approval(movie_api, auth_headers):
    client, app = movie_api
    del app.state.browser_test_storage_state
    executor = ThreadPoolExecutor(max_workers=1)
    pending = executor.submit(_submit, client, auth_headers, "movie-cancel-takeover-0001")
    task_id = None
    try:
        deadline = time.monotonic() + 25
        while time.monotonic() < deadline:
            with app.state.session_factory() as session:
                task = session.scalar(
                    select(TaskRecord).where(
                        TaskRecord.client_request_id == "movie-cancel-takeover-0001"
                    )
                )
                if task and task.browser_control_mode == "takeover_required":
                    task_id = task.id
                    break
            if pending.done():
                pending.result()
            time.sleep(0.1)
        assert task_id is not None, "the browser task should pause at synthetic sign-in"
        taken = client.post(
            f"/api/v1/tasks/{task_id}/browser-control",
            headers=auth_headers,
            json={"action": "take_control"},
        )
        assert taken.status_code == 200
        entered = client.post(
            f"/api/v1/tasks/{task_id}/browser-input",
            headers=auth_headers,
            json={"action": "text", "text": "synthetic-private-value"},
        )
        assert entered.status_code == 200
        cancelled = client.post(f"/api/v1/tasks/{task_id}/cancel", headers=auth_headers)
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "cancelled"
        completed = pending.result(timeout=15).json()
        assert completed["status"] == "cancelled"
        with app.state.session_factory() as session:
            assert (
                session.scalar(
                    select(MovieBookingReservationRecord).where(
                        MovieBookingReservationRecord.task_id == task_id
                    )
                )
                is None
            )
            assert (
                session.scalar(select(ApprovalRecord).where(ApprovalRecord.task_id == task_id))
                is None
            )
            events = session.scalars(
                select(TaskEventRecord).where(TaskEventRecord.task_id == task_id)
            ).all()
            assert any(event.event_type == "task.cancelled" for event in events)
            assert "synthetic-private-value" not in " ".join(str(event.data) for event in events)
        with pytest.raises(KeyError):
            app.state.browser_handoffs.state("test-user", task_id)
    finally:
        if task_id and not pending.done():
            client.post(f"/api/v1/tasks/{task_id}/cancel", headers=auth_headers)
        executor.shutdown(wait=True, cancel_futures=True)


def test_expired_encrypted_browser_session_cleanup_preserves_active_sessions(movie_api):
    _, app = movie_api
    now = utc_now()
    with app.state.session_factory() as session:
        session.add_all(
            [
                BrowserSavedSessionRecord(
                    user_id="expired-user",
                    site="aster-cinema",
                    encrypted_state=b"expired-encrypted-state",
                    expires_at=now - timedelta(seconds=1),
                ),
                BrowserSavedSessionRecord(
                    user_id="active-user",
                    site="aster-cinema",
                    encrypted_state=b"active-encrypted-state",
                    expires_at=now + timedelta(days=1),
                ),
            ]
        )
        session.commit()

    from aster_backend.main import purge_expired_browser_sessions

    assert purge_expired_browser_sessions(app.state.session_factory) == 1
    with app.state.session_factory() as session:
        rows = session.scalars(select(BrowserSavedSessionRecord)).all()
        assert [(row.user_id, row.encrypted_state) for row in rows] == [
            ("active-user", b"active-encrypted-state")
        ]


def test_corrupt_saved_browser_state_returns_safe_conflict(movie_api, auth_headers):
    client, app = movie_api
    task_id = str(uuid4())
    with app.state.session_factory() as session:
        session.add(
            TaskRecord(
                id=task_id,
                user_id="test-user",
                client_request_id="corrupt-saved-browser-state",
                command="synthetic browser task",
                status="waiting_for_input",
                browser_active=True,
                browser_control_mode="human",
                sequence=0,
            )
        )
        saved = BrowserSavedSessionRecord(
            user_id="test-user",
            site="aster-cinema",
            encrypted_state=b"not-valid-encrypted-state",
            expires_at=utc_now() + timedelta(days=1),
        )
        session.add(saved)
        session.commit()
        saved_id = saved.id

    app.state.browser_handoffs.register("test-user", task_id)
    app.state.browser_handoffs.require_intervention("test-user", task_id, "login_required")
    app.state.browser_handoffs.take_control("test-user", task_id)
    response = client.post(
        f"/api/v1/tasks/{task_id}/browser-saved-session",
        headers=auth_headers,
        json={"session_id": saved_id},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "browser_saved_session_unavailable"
    assert app.state.browser_handoffs.next_command("test-user", task_id) is None
    app.state.browser_handoffs.unregister("test-user", task_id)


def test_movie_booking_requires_explicit_approval_and_verifies_synthetic_checkout(
    movie_api, auth_headers
):
    client, app = movie_api
    task = _submit(client, auth_headers, "movie-task-approve-0001").json()
    with app.state.session_factory() as session:
        row = session.scalar(
            select(MovieBookingReservationRecord).where(
                MovieBookingReservationRecord.task_id == task["task_id"]
            )
        )
        assert row.status == "prepared"
        assert row.confirmation is None
    response = client.post(
        f"/api/v1/approvals/{task['approval']['approval_id']}/decision",
        headers=auth_headers,
        json={
            "decision": "approve",
            "idempotency_key": "movie-approval-key-0001",
        },
    )
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "completed"
    assert result["result"]["verified"] is True
    assert result["result"]["simulated"] is True
    assert result["result"]["output"]["confirmation"]["booking_code"].startswith("ASTER-")
    with app.state.session_factory() as session:
        row = session.scalar(
            select(MovieBookingReservationRecord).where(
                MovieBookingReservationRecord.task_id == task["task_id"]
            )
        )
        claims = session.scalars(
            select(MovieSeatClaimRecord).where(MovieSeatClaimRecord.reservation_id == row.id)
        ).all()
        assert row.status == "confirmed" and verify_confirmation(row)
        assert all(claim.expires_at.year == 9999 for claim in claims)


def test_changed_movie_price_replaces_approval_before_checkout(movie_api, auth_headers):
    client, app = movie_api
    task = _submit(client, auth_headers, "movie-price-changed-approval-0001").json()
    with app.state.session_factory() as session:
        reservation = session.scalar(
            select(MovieBookingReservationRecord).where(
                MovieBookingReservationRecord.task_id == task["task_id"]
            )
        )
        changed = dict(reservation.details)
        changed["unit_price"] += 25
        changed["total_price"] += 50
        reservation.details = changed
        session.commit()

    response = client.post(
        f"/api/v1/approvals/{task['approval']['approval_id']}/decision",
        headers=auth_headers,
        json={"decision": "approve", "idempotency_key": "movie-old-price-approve-0001"},
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["status"] == "waiting_for_approval"
    assert updated["approval"]["approval_id"] != task["approval"]["approval_id"]
    assert updated["approval"]["parameters"]["total_price"] == changed["total_price"]
    assert updated["result"]["approval_changes"] == [
        {
            "field": "unit_price",
            "approved": task["approval"]["parameters"]["unit_price"],
            "current": changed["unit_price"],
        },
        {
            "field": "total_price",
            "approved": task["approval"]["parameters"]["total_price"],
            "current": changed["total_price"],
        },
    ]
    assert "₹" in updated["result"]["message"]
    with app.state.session_factory() as session:
        reservation = session.scalar(
            select(MovieBookingReservationRecord).where(
                MovieBookingReservationRecord.task_id == task["task_id"]
            )
        )
        old_approval = session.get(ApprovalRecord, task["approval"]["approval_id"])
        assert reservation.status == "prepared"
        assert reservation.confirmation is None
        assert old_approval.status == "superseded"

    rejected = client.post(
        f"/api/v1/approvals/{updated['approval']['approval_id']}/decision",
        headers=auth_headers,
        json={"decision": "reject", "idempotency_key": "movie-new-price-reject-0001"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"


def test_545_pm_evening_booking_waits_for_approval_then_verifies(movie_api, auth_headers):
    client, app = movie_api
    app.state.agent_model = MovieWorkflowModel(movie_name="Moonlit Monsoon", showtime="17:45")
    task = _submit(client, auth_headers, "movie-task-545pm-evening-0001").json()
    assert task["status"] == "waiting_for_approval"
    assert task["error_code"] is None
    approval = task["approval"]
    details = approval["parameters"]
    assert details["showtime"] == "17:45"
    assert details["seats"] == ["A1", "A2"]
    assert details["unit_price"] == 215
    assert details["total_price"] == 430

    with app.state.session_factory() as session:
        reservation = session.scalar(
            select(MovieBookingReservationRecord).where(
                MovieBookingReservationRecord.task_id == task["task_id"]
            )
        )
        assert reservation.status == "prepared"
        assert reservation.confirmation is None

    response = client.post(
        f"/api/v1/approvals/{approval['approval_id']}/decision",
        headers=auth_headers,
        json={"decision": "approve", "idempotency_key": "movie-approval-545pm-0001"},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "completed"
    assert result["result"]["verified"] is True
    assert result["result"]["simulated"] is True
    assert result["result"]["output"]["confirmation"]["details"]["total_price"] == 430


def test_rejected_movie_approval_never_confirms_reservation(movie_api, auth_headers):
    client, app = movie_api
    task = _submit(client, auth_headers, "movie-task-reject-0001").json()
    rejected = client.post(
        f"/api/v1/approvals/{task['approval']['approval_id']}/decision",
        headers=auth_headers,
        json={
            "decision": "reject",
            "idempotency_key": "movie-rejection-key-0001",
        },
    ).json()
    assert rejected["status"] == "rejected"
    with app.state.session_factory() as session:
        row = session.scalar(
            select(MovieBookingReservationRecord).where(
                MovieBookingReservationRecord.task_id == task["task_id"]
            )
        )
        assert row.status == "prepared"
        assert row.confirmation is None


def test_ordinary_approval_cannot_change_persisted_movie_details(movie_api, auth_headers):
    client, app = movie_api
    task = _submit(client, auth_headers, "movie-task-bind-0001").json()
    with app.state.session_factory() as session:
        approval = session.get(ApprovalRecord, task["approval"]["approval_id"])
        approval.parameters = {
            **approval.parameters,
            "total_price": approval.parameters["total_price"] + 1,
        }
        session.commit()
    response = client.post(
        f"/api/v1/approvals/{task['approval']['approval_id']}/decision",
        headers=auth_headers,
        json={
            "decision": "approve",
            "idempotency_key": "movie-tamper-key-0001",
        },
    )
    assert response.status_code == 409


def test_movie_objective_constraints_reject_nonadjacent_or_over_budget_selection():
    details = {
        "movie_name": "Synthetic film",
        "theatre_name": "Aster PVR Central",
        "show_date": (
            datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)
        ).isoformat(),
        "show_date_label": "Tomorrow",
        "showtime": "19:00",
        "seats": ["A1", "A3"],
        "ticket_count": 2,
        "unit_price": 250,
        "total_price": 500,
        "currency": "INR",
        "show_id": "show-1",
    }
    from aster_backend.movie_booking import validate_objective

    details.update(showtime="17:45", unit_price=215, total_price=430, seats=["A1", "A2"])
    validate_objective(
        details,
        "Find two tickets for tomorrow evening, select adjacent seats under ₹600",
    )
    details["seats"] = ["A1", "A3"]
    with pytest.raises(ValueError, match="movie_booking_seats_not_adjacent"):
        validate_objective(
            details, "Find two tickets for tomorrow evening, select adjacent seats under ₹600"
        )
    details["seats"] = ["A1", "A2"]
    details["showtime"] = "16:45"
    with pytest.raises(ValueError, match="movie_booking_time_mismatch"):
        validate_objective(
            details,
            "Find two tickets for tomorrow evening, select adjacent seats under ₹600",
        )
    details["showtime"] = "19:00"
    details["total_price"] = 650
    with pytest.raises(ValueError, match="movie_booking_budget_exceeded"):
        validate_objective(details, "Find two tickets for tomorrow evening under ₹600")


def test_reservation_is_user_scoped_and_duplicate_claim_fails(api):
    _, app, _ = api
    details = {
        "movie_name": "A",
        "theatre_name": "T",
        "show_date": (
            datetime.now(ZoneInfo("Asia/Kolkata")).date() + timedelta(days=1)
        ).isoformat(),
        "show_date_label": "Tomorrow",
        "showtime": "19:00",
        "seats": ["A1", "A2"],
        "ticket_count": 2,
        "unit_price": 100,
        "total_price": 200,
        "currency": "INR",
        "show_id": "show-unique",
    }
    with app.state.session_factory() as session:
        task = "task-duplicate-test"
        session.add(
            __import__("aster_backend.models", fromlist=["TaskRecord"]).TaskRecord(
                id=task,
                user_id="user-a",
                client_request_id="movie-req-a",
                command="book",
                status="planning",
            )
        )
        session.commit()
        reserve_booking(
            session,
            user_id="user-a",
            task_id=task,
            details=details,
            objective="two tickets tomorrow evening under ₹300",
        )
        with pytest.raises(ValueError, match="movie_duplicate_action_blocked"):
            reserve_booking(
                session,
                user_id="user-a",
                task_id=task,
                details=details,
                objective="two tickets tomorrow evening under ₹300",
            )
        other_task = "task-user-isolation"
        from aster_backend.models import TaskRecord

        session.add(
            TaskRecord(
                id=other_task,
                user_id="user-b",
                client_request_id="movie-req-b",
                command="book",
                status="planning",
            )
        )
        session.commit()
        other_user_reservation = reserve_booking(
            session,
            user_id="user-b",
            task_id=other_task,
            details=details,
            objective="two tickets tomorrow evening under ₹300",
        )
        assert other_user_reservation.user_id == "user-b"


def test_executing_booking_becomes_unknown_after_backend_restart(movie_api, auth_headers):
    from aster_backend.main import create_app
    from aster_backend.models import TaskRecord

    client, app = movie_api
    task = _submit(client, auth_headers, "movie-task-restart-0001").json()
    with app.state.session_factory() as session:
        row = session.scalar(
            select(MovieBookingReservationRecord).where(
                MovieBookingReservationRecord.task_id == task["task_id"]
            )
        )
        task_row = session.get(TaskRecord, task["task_id"])
        row.status = "executing"
        task_row.status = "executing"
        session.commit()

    restarted = create_app(
        app.state.settings,
        database_engine=app.state.session_factory.kw["bind"],
        agent_model=app.state.agent_model,
    )
    with __import__("fastapi.testclient", fromlist=["TestClient"]).TestClient(
        restarted
    ) as restarted_client:
        recovered = restarted_client.get(
            f"/api/v1/tasks/{task['task_id']}", headers=auth_headers
        ).json()
        assert recovered["status"] == "outcome_unknown"
        assert recovered["error_code"] == "movie_booking_outcome_unknown"
        checked = restarted_client.post(
            f"/api/v1/tasks/{task['task_id']}/movie-booking/reconcile",
            headers=auth_headers,
        ).json()
        assert checked["status"] == "outcome_unknown"
        with restarted.state.session_factory() as session:
            durable = session.scalar(
                select(MovieBookingReservationRecord).where(
                    MovieBookingReservationRecord.task_id == task["task_id"]
                )
            )
            assert durable.status == "outcome_unknown"
            assert durable.confirmation is None
