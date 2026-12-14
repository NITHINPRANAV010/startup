from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class ToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CalendarAvailabilityInput(ToolInput):
    date: date
    time_window: Literal["morning", "afternoon", "evening"]
    duration_minutes: int = Field(ge=15, le=480)
    timezone: str = "Asia/Kolkata"

    @field_validator("timezone")
    @classmethod
    def availability_timezone_exists(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Unknown timezone") from exc
        return value


class CalendarEventInput(ToolInput):
    title: str = Field(min_length=1, max_length=160)
    start_at: datetime
    end_at: datetime
    timezone: str = Field(min_length=1, max_length=80)
    attendees: list[str] = Field(default_factory=list, max_length=30)
    location: str | None = Field(default=None, max_length=300)
    description: str | None = Field(default=None, max_length=2000)

    @field_validator("start_at", "end_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Date and time must include a timezone offset")
        return value

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Unknown timezone") from exc
        return value

    @model_validator(mode="after")
    def validate_event_window(self):
        zone = ZoneInfo(self.timezone)
        if (
            self.start_at.astimezone(zone).utcoffset() != self.start_at.utcoffset()
            or self.end_at.astimezone(zone).utcoffset() != self.end_at.utcoffset()
        ):
            raise ValueError("Event offsets must match the named timezone")
        if self.end_at <= self.start_at:
            raise ValueError("Event end must be after its start")
        if self.end_at - self.start_at > timedelta(hours=8):
            raise ValueError("Event duration cannot exceed eight hours")
        return self


class GmailSearchInput(ToolInput):
    query: str = Field(min_length=1, max_length=300)
    max_results: int = Field(default=5, ge=1, le=10)

    @field_validator("query")
    @classmethod
    def clean_query(cls, value: str) -> str:
        if any(ord(char) < 32 for char in value):
            raise ValueError("Invalid Gmail query")
        return value.strip()


class GmailReadThreadInput(ToolInput):
    thread_id: str = Field(min_length=1, max_length=255)

    @field_validator("thread_id")
    @classmethod
    def safe_thread_id(cls, value: str) -> str:
        if not value or any(
            char not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
            for char in value
        ):
            raise ValueError("Invalid Gmail thread id")
        return value


class EmailDraftInput(ToolInput):
    to: list[str] = Field(min_length=1, max_length=20)
    cc: list[str] = Field(default_factory=list, max_length=20)
    bcc: list[str] = Field(default_factory=list, max_length=20)
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=12000)
    # Aster does not upload or store files yet. Non-empty lists are rejected by the real adapter.
    attachments: list[str] = Field(default_factory=list, max_length=10)

    @field_validator("to", "cc", "bcc")
    @classmethod
    def validate_addresses(cls, values: list[str]) -> list[str]:
        import re

        pattern = re.compile(r"^[^\s<>@,;]+@[^\s<>@,;]+$")
        if any(not pattern.fullmatch(value) or "\r" in value or "\n" in value for value in values):
            raise ValueError("Invalid email address")
        return values

    @field_validator("attachments")
    @classmethod
    def attachments_not_supported(cls, values: list[str]) -> list[str]:
        if values:
            raise ValueError("Email attachments are not supported yet")
        return values

    @field_validator("subject", "body")
    @classmethod
    def reject_header_injection(cls, value: str, info) -> str:
        if info.field_name == "subject" and ("\r" in value or "\n" in value):
            raise ValueError("Invalid email subject")
        return value


class ReminderInput(ToolInput):
    title: str = Field(min_length=1, max_length=160)
    remind_at: datetime
    timezone: str = Field(min_length=1, max_length=80)

    @field_validator("remind_at")
    @classmethod
    def reminder_must_be_aware(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Reminder time must include a timezone offset")
        return value

    @field_validator("timezone")
    @classmethod
    def reminder_timezone_exists(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("Unknown timezone") from exc
        return value


class DeviceStatusInput(ToolInput):
    device_name: str = Field(min_length=1, max_length=100)


class DeviceControlInput(ToolInput):
    device_id: str = Field(min_length=1, max_length=100)
    command: Literal["turn_on", "turn_off", "lock", "unlock"]


@dataclass(frozen=True)
class ToolContext:
    user_id: str
    task_id: str
    prior_tool_results: dict[str, dict[str, Any]] | None = None


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    input_model: type[ToolInput]
    required_permissions: frozenset[str]
    risk: Literal["read", "low", "sensitive"]
    requires_approval: bool
    handler: Callable[[ToolInput, ToolContext], dict[str, Any]]
    verifier: Callable[[ToolInput, dict[str, Any], ToolContext], bool]
    audit_result: Callable[[dict[str, Any]], dict[str, Any]] | None = None
    contains_user_content: bool = False
    timeout_seconds: int = 10
    max_attempts: int = 1
    simulated: bool = True

    def llm_declaration(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.input_model.model_json_schema(),
        }


class MockCalendarAdapter:
    """Explicitly simulated Calendar boundary; replace this adapter for Google OAuth."""

    def availability(
        self, values: CalendarAvailabilityInput, context: ToolContext
    ) -> dict[str, Any]:
        zone = ZoneInfo(values.timezone)
        base = datetime.combine(values.date, time.min, zone)
        windows = {"morning": (9, 12), "afternoon": (13, 17), "evening": (18, 21)}
        start_hour, end_hour = windows[values.time_window]
        duration = timedelta(minutes=values.duration_minutes)
        window_start = base.replace(hour=start_hour, minute=0)
        window_end = base.replace(hour=end_hour, minute=0)
        starts = [window_start]
        second_start = window_start + max(duration, timedelta(hours=1))
        if second_start + duration <= window_end:
            starts.append(second_start)
        slots = [(start, start + duration) for start in starts if start + duration <= window_end]
        return {
            "simulated": True,
            "date": values.date.isoformat(),
            "time_window": values.time_window,
            "timezone": values.timezone,
            "available_slots": [
                {"start_at": start.isoformat(), "end_at": end.isoformat()} for start, end in slots
            ],
            "note": "Simulated availability; no connected calendar was queried.",
        }

    def create_event(self, values: CalendarEventInput, context: ToolContext) -> dict[str, Any]:
        availability = (context.prior_tool_results or {}).get("calendar_availability")
        if not isinstance(availability, dict) or availability.get("simulated") is not True:
            raise ValueError("calendar_availability_required")
        if not is_calendar_slot_available(values, availability):
            raise ValueError("calendar_slot_unavailable")
        return {
            "simulated": True,
            "event_id": f"demo-{context.task_id[:12]}",
            "title": values.title,
            "start_at": values.start_at.isoformat(),
            "end_at": values.end_at.isoformat(),
            "timezone": values.timezone,
            "attendees": values.attendees,
            "location": values.location,
            "note": "Simulated event only; nothing was written to Google Calendar.",
        }

    @staticmethod
    def verify_event(values: CalendarEventInput, result: dict[str, Any], _: ToolContext) -> bool:
        return (
            result.get("simulated") is True
            and result.get("title") == values.title
            and result.get("start_at") == values.start_at.isoformat()
            and result.get("end_at") == values.end_at.isoformat()
            and bool(result.get("event_id"))
        )


def _same_instant(value: datetime, candidate: Any) -> bool:
    if not isinstance(candidate, str):
        return False
    try:
        parsed = datetime.fromisoformat(candidate)
    except ValueError:
        return False
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return False
    return value.astimezone(UTC) == parsed.astimezone(UTC)


def is_calendar_slot_available(
    values: CalendarEventInput, availability: dict[str, Any], *, expected_simulated: bool = True
) -> bool:
    slots = availability.get("available_slots")
    return (
        availability.get("simulated") is expected_simulated
        and availability.get("timezone") == values.timezone
        and isinstance(slots, list)
        and any(
            isinstance(slot, dict)
            and _same_instant(values.start_at, slot.get("start_at"))
            and _same_instant(values.end_at, slot.get("end_at"))
            for slot in slots
        )
    )


def _identity_verifier(_: ToolInput, result: dict[str, Any], __: ToolContext) -> bool:
    return bool(result.get("simulated") is True)


def build_tool_registry(calendar: MockCalendarAdapter | None = None) -> dict[str, ToolSpec]:
    calendar = calendar or MockCalendarAdapter()

    def availability(raw: ToolInput, context: ToolContext) -> dict[str, Any]:
        return calendar.availability(
            CalendarAvailabilityInput.model_validate(raw.model_dump()), context
        )

    def create_event(raw: ToolInput, context: ToolContext) -> dict[str, Any]:
        return calendar.create_event(CalendarEventInput.model_validate(raw.model_dump()), context)

    return {
        "calendar_availability": ToolSpec(
            name="calendar_availability",
            description="Check free time for a date and part of day in the configured timezone.",
            input_model=CalendarAvailabilityInput,
            required_permissions=frozenset({"calendar:read"}),
            risk="read",
            requires_approval=False,
            handler=availability,
            verifier=_identity_verifier,
        ),
        "calendar_create_event": ToolSpec(
            name="calendar_create_event",
            description="Prepare a calendar event; approval is always required before execution.",
            input_model=CalendarEventInput,
            required_permissions=frozenset({"calendar:write"}),
            risk="sensitive",
            requires_approval=True,
            handler=create_event,
            verifier=calendar.verify_event,
        ),
        "email_draft": ToolSpec(
            name="email_draft",
            description="Create a local email draft; do not send email.",
            input_model=EmailDraftInput,
            required_permissions=frozenset({"email:draft"}),
            risk="sensitive",
            requires_approval=True,
            handler=lambda values, _: {
                "simulated": True,
                "draft": values.model_dump(mode="json"),
                "note": "Simulated draft; not saved or sent.",
            },
            verifier=_identity_verifier,
        ),
        "reminder_create": ToolSpec(
            name="reminder_create",
            description="Create a reminder at the requested time.",
            input_model=ReminderInput,
            required_permissions=frozenset({"reminders:write"}),
            risk="low",
            requires_approval=True,
            handler=lambda values, _: {
                "simulated": True,
                "reminder": values.model_dump(mode="json"),
                "note": "Simulated reminder; no notification was scheduled.",
            },
            verifier=_identity_verifier,
        ),
        "smart_device_status": ToolSpec(
            name="smart_device_status",
            description="Read a smart device's current status.",
            input_model=DeviceStatusInput,
            required_permissions=frozenset({"devices:read"}),
            risk="read",
            requires_approval=False,
            handler=lambda values, _: {
                "simulated": True,
                "device_name": values.model_dump()["device_name"],
                "status": "unknown (simulated)",
            },
            verifier=_identity_verifier,
        ),
        "smart_device_control": ToolSpec(
            name="smart_device_control",
            description="Control a smart device. This action always requires user approval.",
            input_model=DeviceControlInput,
            required_permissions=frozenset({"devices:control"}),
            risk="sensitive",
            requires_approval=True,
            handler=lambda values, _: {
                "simulated": True,
                **values.model_dump(),
                "note": "Simulated device control; no device was changed.",
            },
            verifier=_identity_verifier,
        ),
    }
