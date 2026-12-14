"""Real primary-calendar adapter; every call validates the user's connection."""

import hashlib
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from aster_backend.config import Settings
from aster_backend.google_calendar import (
    CalendarProviderError,
    GoogleCalendarClient,
    GoogleOAuthClient,
    decrypt_tokens,
    encrypt_tokens,
    interval_available,
    require_scopes,
)
from aster_backend.models import GoogleCalendarConnectionRecord
from aster_backend.tools import (
    CalendarAvailabilityInput,
    CalendarEventInput,
    ToolContext,
    is_calendar_slot_available,
)


class GoogleCalendarAdapter:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def _client(self, user_id: str) -> GoogleCalendarClient:
        # Re-read connection and scopes at execution time, including after approval.
        self.session.expire_all()
        record = self.session.get(GoogleCalendarConnectionRecord, user_id)
        if record is None:
            raise CalendarProviderError("google_calendar_not_connected")
        require_scopes(set(record.granted_scopes))
        tokens = decrypt_tokens(self.settings.oauth_token_encryption_key, record.encrypted_tokens)
        try:
            expires = datetime.fromisoformat(tokens["expires_at"])
            if expires.tzinfo is None:
                raise ValueError
        except (KeyError, TypeError, ValueError):
            raise CalendarProviderError("google_token_expiry_invalid") from None
        if expires <= datetime.now(UTC) + timedelta(seconds=60):
            refresh = tokens.get("refresh_token")
            if not refresh:
                raise CalendarProviderError("google_reconnect_required")
            oauth = GoogleOAuthClient(
                self.settings.google_oauth_client_id,
                self.settings.google_oauth_client_secret,
                self.settings.google_oauth_redirect_uri,
            )
            new_tokens = oauth.refresh(refresh)
            if "scope" in new_tokens:
                require_scopes(set(new_tokens["scope"].split()))
            tokens.update(new_tokens)
            tokens["refresh_token"] = new_tokens.get("refresh_token") or refresh
            tokens["expires_at"] = (
                datetime.now(UTC) + timedelta(seconds=int(new_tokens.get("expires_in", 0)))
            ).isoformat()
            record.encrypted_tokens = encrypt_tokens(
                self.settings.oauth_token_encryption_key, tokens
            )
            self.session.commit()
        token = tokens.get("access_token")
        if not token:
            raise CalendarProviderError("google_reconnect_required")
        return GoogleCalendarClient(token)

    def availability(self, values: CalendarAvailabilityInput, context: ToolContext) -> dict:
        zone = ZoneInfo(values.timezone)
        hours = {"morning": (9, 12), "afternoon": (13, 17), "evening": (18, 21)}
        start_hour, end_hour = hours[values.time_window]
        start = datetime.combine(values.date, time(start_hour), zone)
        end = datetime.combine(values.date, time(end_hour), zone)
        client = self._client(context.user_id)
        busy = client.free_busy(start, end)
        duration = timedelta(minutes=values.duration_minutes)
        slots = []
        candidate = start.astimezone(UTC)
        end_utc = end.astimezone(UTC)
        while candidate + duration <= end_utc and len(slots) < 8:
            finish = candidate + duration
            if interval_available(candidate, finish, busy):
                slots.append(
                    {
                        "start_at": candidate.astimezone(zone).isoformat(),
                        "end_at": finish.astimezone(zone).isoformat(),
                    }
                )
            candidate += timedelta(minutes=30)
        return {
            "simulated": False,
            "date": values.date.isoformat(),
            "time_window": values.time_window,
            "timezone": values.timezone,
            "available_slots": slots,
            "source": "google_calendar",
        }

    def create_event(self, values: CalendarEventInput, context: ToolContext) -> dict:
        previous = (context.prior_tool_results or {}).get("calendar_availability")
        if (
            not previous
            or previous.get("simulated") is not False
            or not is_calendar_slot_available(values, previous, expected_simulated=False)
        ):
            raise CalendarProviderError("calendar_availability_required")
        client = self._client(context.user_id)
        event_id = hashlib.sha256(("aster-calendar:" + context.task_id).encode()).hexdigest()[:40]
        event = client.get_event(event_id)
        if event is None:
            busy = client.free_busy(values.start_at, values.end_at)
            if not interval_available(values.start_at, values.end_at, busy):
                raise CalendarProviderError("calendar_slot_unavailable")
            payload = {
                "id": event_id,
                "summary": values.title,
                "start": {"dateTime": values.start_at.isoformat(), "timeZone": values.timezone},
                "end": {"dateTime": values.end_at.isoformat(), "timeZone": values.timezone},
                "attendees": [{"email": address} for address in values.attendees],
            }
            if values.location is not None:
                payload["location"] = values.location
            if values.description is not None:
                payload["description"] = values.description
            client.insert_event(payload)
            event = client.get_event(event_id)
        if not event or not self._matches(values, event, event_id):
            raise CalendarProviderError("calendar_verification_failed")
        return {
            "simulated": False,
            "event_id": event_id,
            "title": values.title,
            "start_at": values.start_at.isoformat(),
            "end_at": values.end_at.isoformat(),
            "timezone": values.timezone,
            "source": "google_calendar",
            "google_verified": True,
        }

    @staticmethod
    def _matches(values: CalendarEventInput, event: dict, event_id: str) -> bool:
        try:
            start = datetime.fromisoformat(event["start"]["dateTime"].replace("Z", "+00:00"))
            end = datetime.fromisoformat(event["end"]["dateTime"].replace("Z", "+00:00"))
            attendees = {item["email"].lower() for item in event.get("attendees", [])}
            if start.tzinfo is None or end.tzinfo is None:
                return False
            return (
                event.get("id") == event_id
                and event.get("status") != "cancelled"
                and event.get("summary") == values.title
                and start.astimezone(UTC) == values.start_at.astimezone(UTC)
                and end.astimezone(UTC) == values.end_at.astimezone(UTC)
                and attendees == {address.lower() for address in values.attendees}
                and event.get("location") == values.location
                and event.get("description") == values.description
            )
        except (AttributeError, KeyError, TypeError, ValueError):
            return False

    @staticmethod
    def verify_event(values: CalendarEventInput, result: dict, context: ToolContext) -> bool:
        return result.get("simulated") is False and result.get("google_verified") is True
