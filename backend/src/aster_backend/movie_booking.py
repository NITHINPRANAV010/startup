"""Approval-bound reservations for the controlled synthetic movie site."""

from __future__ import annotations

import hashlib
import json
import re
from datetime import UTC, datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

from pydantic import Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from aster_backend.models import (
    ApprovalRecord,
    MovieBookingReservationRecord,
    MovieSeatClaimRecord,
    utc_now,
)
from aster_backend.tools import ToolInput

LOCAL_ZONE = ZoneInfo("Asia/Kolkata")
EVENING_START_HOUR = 17


class MovieBookingConfirmInput(ToolInput):
    booking_ref: str = Field(pattern=r"^[0-9a-f-]{36}$")


class MovieBookingOutcomeUnknown(RuntimeError):
    """The approved synthetic checkout may have completed; it must not be repeated."""


def _adjacent(seats: list[str]) -> bool:
    if len(seats) < 2:
        return True
    parsed = []
    for seat in seats:
        match = re.fullmatch(r"([A-D])([1-8])", seat)
        if not match:
            return False
        parsed.append((match.group(1), int(match.group(2))))
    rows = {row for row, _ in parsed}
    columns = sorted(column for _, column in parsed)
    return len(rows) == 1 and columns == list(range(columns[0], columns[0] + len(columns)))


def validate_objective(details: dict, objective: str) -> None:
    seats = details.get("seats")
    if not isinstance(seats, list) or not seats or len(set(seats)) != len(seats):
        raise ValueError("movie_booking_seats_invalid")
    count = re.search(r"\b(one|two|three|four|\d+)\s+(?:movie\s+)?tickets?\b", objective, re.I)
    if count:
        words = {"one": 1, "two": 2, "three": 3, "four": 4}
        expected = words.get(
            count.group(1).casefold(), int(count.group(1)) if count.group(1).isdigit() else 0
        )
        if len(seats) != expected:
            raise ValueError("movie_booking_ticket_count_mismatch")
    budget = re.search(
        r"(?:under|below|within|budget(?:\s+of)?)\s*(?:₹|rs\.?\s*)?(\d{2,6})", objective, re.I
    )
    if budget and int(details.get("total_price", 0)) > int(budget.group(1)):
        raise ValueError("movie_booking_budget_exceeded")
    if re.search(r"\badjacent\b", objective, re.I) and not _adjacent(seats):
        raise ValueError("movie_booking_seats_not_adjacent")
    try:
        show_date = datetime.fromisoformat(details["show_date"]).date()
        show_time = datetime.strptime(details["showtime"], "%H:%M").time()
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("movie_booking_schedule_invalid") from exc
    if re.search(r"\btomorrow\b", objective, re.I):
        tomorrow = datetime.now(LOCAL_ZONE).date() + timedelta(days=1)
        if show_date != tomorrow:
            raise ValueError("movie_booking_date_mismatch")
    if re.search(r"\bevening\b", objective, re.I) and not (
        EVENING_START_HOUR <= show_time.hour < 23
    ):
        raise ValueError("movie_booking_time_mismatch")
    if len(seats) * int(details.get("unit_price", 0)) != int(details.get("total_price", -1)):
        raise ValueError("movie_booking_price_mismatch")
    if not all(
        isinstance(details.get(key), str) and details[key]
        for key in ("movie_name", "theatre_name", "show_id", "show_date_label", "showtime")
    ):
        raise ValueError("movie_booking_details_invalid")
    if details.get("currency") != "INR":
        raise ValueError("movie_booking_currency_invalid")


def approval_view(reservation: MovieBookingReservationRecord) -> dict:
    return {
        "booking_ref": reservation.booking_ref,
        **reservation.details,
        "exact_action": (
            "Complete this synthetic movie booking; no real booking or payment will occur."
        ),
        "execution_environment": "controlled simulation",
    }


def reserve_booking(
    session: Session,
    *,
    user_id: str,
    task_id: str,
    details: dict,
    objective: str,
) -> MovieBookingReservationRecord:
    validate_objective(details, objective)
    canonical = json.dumps(
        {"user_id": user_id, **details}, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    fingerprint = hashlib.sha256(canonical.encode()).hexdigest()
    existing = session.scalar(
        select(MovieBookingReservationRecord).where(
            MovieBookingReservationRecord.user_id == user_id,
            MovieBookingReservationRecord.fingerprint == fingerprint,
        )
    )
    if existing:
        raise ValueError("movie_duplicate_action_blocked")
    session.execute(
        delete(MovieSeatClaimRecord).where(
            MovieSeatClaimRecord.user_id == user_id,
            MovieSeatClaimRecord.expires_at < utc_now(),
        )
    )
    reservation = MovieBookingReservationRecord(
        user_id=user_id,
        task_id=task_id,
        booking_ref=str(uuid4()),
        fingerprint=fingerprint,
        status="prepared",
        show_id=details["show_id"],
        seat_ids=details["seats"],
        details=details,
        expires_at=utc_now() + timedelta(minutes=15),
    )
    try:
        with session.begin_nested():
            session.add(reservation)
            session.flush()
            for seat in details["seats"]:
                session.add(
                    MovieSeatClaimRecord(
                        user_id=user_id,
                        reservation_id=reservation.id,
                        show_id=details["show_id"],
                        seat_id=seat,
                        expires_at=reservation.expires_at,
                    )
                )
            session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise ValueError("movie_duplicate_action_blocked") from exc
    session.commit()
    session.refresh(reservation)
    return reservation


def find_reservation(session: Session, user_id: str, task_id: str, booking_ref: str):
    return session.scalar(
        select(MovieBookingReservationRecord)
        .where(
            MovieBookingReservationRecord.user_id == user_id,
            MovieBookingReservationRecord.task_id == task_id,
            MovieBookingReservationRecord.booking_ref == booking_ref,
        )
        .with_for_update()
    )


def approved_details_match(
    session: Session, user_id: str, task_id: str, reservation: MovieBookingReservationRecord
) -> bool:
    approval = session.scalar(
        select(ApprovalRecord).where(
            ApprovalRecord.user_id == user_id,
            ApprovalRecord.task_id == task_id,
            ApprovalRecord.action_name == "movie_booking_confirm",
            ApprovalRecord.status == "approved",
        )
    )
    return bool(approval and approval.parameters == approval_view(reservation))


def verify_confirmation(reservation: MovieBookingReservationRecord) -> bool:
    confirmation = reservation.confirmation or {}
    return bool(
        reservation.status == "confirmed"
        and confirmation.get("status") == "confirmed"
        and confirmation.get("booking_code") == f"ASTER-{reservation.booking_ref[:8].upper()}"
        and confirmation.get("details") == reservation.details
    )


def mark_unknown(session: Session, reservation: MovieBookingReservationRecord) -> None:
    if reservation.status != "confirmed":
        reservation.status = "outcome_unknown"
        reservation.updated_at = datetime.now(UTC)
