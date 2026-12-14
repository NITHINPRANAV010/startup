"""Google Calendar provider primitives; not yet connected to the agent or API."""

from datetime import UTC, datetime
from typing import Any

import httpx
from cryptography.fernet import Fernet, InvalidToken

FREEBUSY_SCOPE = "https://www.googleapis.com/auth/calendar.freebusy"
EVENTS_SCOPE = "https://www.googleapis.com/auth/calendar.events.owned"
REQUIRED_SCOPES = frozenset({FREEBUSY_SCOPE, EVENTS_SCOPE})
GOOGLE_CALENDAR_API = "https://www.googleapis.com/calendar/v3"


class CalendarProviderError(Exception):
    """A sanitized provider error that must not include OAuth tokens."""


def encrypt_tokens(key: str, tokens: dict[str, Any]) -> bytes:
    import json

    return Fernet(key.encode("ascii")).encrypt(json.dumps(tokens).encode("utf-8"))


def decrypt_tokens(key: str, ciphertext: bytes) -> dict[str, Any]:
    import json

    try:
        value = json.loads(Fernet(key.encode("ascii")).decrypt(ciphertext))
    except (InvalidToken, ValueError, TypeError) as exc:
        raise CalendarProviderError("token_decryption_failed") from exc
    if not isinstance(value, dict):
        raise CalendarProviderError("token_decryption_failed")
    return value


def require_scopes(scopes: set[str] | frozenset[str]) -> None:
    if not REQUIRED_SCOPES.issubset(scopes):
        raise CalendarProviderError("calendar_scope_missing")


def interval_available(start: datetime, end: datetime, busy: list[dict[str, str]]) -> bool:
    if start.tzinfo is None or end.tzinfo is None or end <= start:
        raise ValueError("An ordered timezone-aware interval is required")
    start, end = start.astimezone(UTC), end.astimezone(UTC)
    for interval in busy:
        try:
            busy_start = datetime.fromisoformat(interval["start"].replace("Z", "+00:00"))
            busy_end = datetime.fromisoformat(interval["end"].replace("Z", "+00:00"))
            if busy_start.tzinfo is None or busy_end.tzinfo is None or busy_end <= busy_start:
                raise ValueError
        except (AttributeError, KeyError, TypeError, ValueError) as exc:
            raise CalendarProviderError("invalid_availability_response") from exc
        if start < busy_end.astimezone(UTC) and end > busy_start.astimezone(UTC):
            return False
    return True


class GoogleCalendarClient:
    def __init__(self, access_token: str, *, client: httpx.Client | None = None) -> None:
        self._access_token = access_token
        self._client = client or httpx.Client(timeout=15)

    def free_busy(self, start: datetime, end: datetime) -> list[dict[str, str]]:
        if start.tzinfo is None or end.tzinfo is None or end <= start:
            raise ValueError("An ordered timezone-aware interval is required")
        try:
            response = self._client.post(
                f"{GOOGLE_CALENDAR_API}/freeBusy",
                headers={"Authorization": f"Bearer {self._access_token}"},
                json={
                    "timeMin": start.isoformat(),
                    "timeMax": end.isoformat(),
                    "items": [{"id": "primary"}],
                },
            )
            response.raise_for_status()
            calendar = response.json()["calendars"]["primary"]
            if calendar.get("errors") or not isinstance(calendar.get("busy"), list):
                raise CalendarProviderError("calendar_availability_failed")
            busy = calendar["busy"]
            interval_available(start, end, busy)
            return busy
        except (httpx.HTTPError, KeyError, TypeError, ValueError) as exc:
            raise CalendarProviderError("calendar_availability_failed") from exc
