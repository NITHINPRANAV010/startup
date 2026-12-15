from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import select

from aster_backend.agent import ModelTurn, ProposedToolCall
from aster_backend.models import (
    ApprovalRecord,
    MovieBookingReservationRecord,
    MovieSeatClaimRecord,
    TaskEventRecord,
)
from aster_backend.movie_booking import reserve_booking, verify_confirmation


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
    client, app, _ = api
    monkeypatch.setenv(
        "PLAYWRIGHT_BROWSERS_PATH",
        str(__import__("pathlib").Path(__file__).parents[1] / "data" / "playwright-browsers"),
    )
    app.state.settings.enable_controlled_browser = True
    app.state.agent_model = MovieWorkflowModel()
    return client, app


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


def test_545_pm_evening_booking_waits_for_approval_then_verifies(movie_api, auth_headers):
    client, app = movie_api
    app.state.agent_model = MovieWorkflowModel(
        movie_name="Moonlit Monsoon", showtime="17:45"
    )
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
