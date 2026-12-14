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


def require_scopes(
    scopes: set[str] | frozenset[str],
    required: set[str] | frozenset[str] = REQUIRED_SCOPES,
    *,
    error_code: str = "calendar_scope_missing",
) -> None:
    if not required.issubset(scopes):
        raise CalendarProviderError(error_code)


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

    def get_event(self, event_id: str) -> dict[str, Any] | None:
        try:
            response = self._client.get(
                f"{GOOGLE_CALENDAR_API}/calendars/primary/events/{event_id}",
                headers={"Authorization": f"Bearer {self._access_token}"},
            )
            if response.status_code == 404:
                return None
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError("invalid event")
            return data
        except (httpx.HTTPError, ValueError):
            raise CalendarProviderError("calendar_read_failed") from None

    def insert_event(self, payload: dict[str, Any]) -> None:
        try:
            response = self._client.post(
                f"{GOOGLE_CALENDAR_API}/calendars/primary/events",
                headers={"Authorization": f"Bearer {self._access_token}"},
                json=payload,
            )
            response.raise_for_status()
        except httpx.HTTPError:
            # A timeout or conflict can mean Google created the event. Never blindly retry.
            raise CalendarProviderError("calendar_creation_outcome_unknown") from None


class GoogleOAuthClient:
    """Google OAuth transport; callers must verify and consume state before exchange."""

    def __init__(
        self,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
        *,
        client: httpx.Client | None = None,
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri
        self._client = client or httpx.Client(timeout=15)

    def authorization_url(
        self,
        state: str,
        code_challenge: str,
        scopes: set[str] | frozenset[str] = REQUIRED_SCOPES,
    ) -> str:
        from urllib.parse import urlencode

        if not state or not code_challenge:
            raise ValueError("OAuth state and PKCE challenge are required")
        params = {
            "client_id": self._client_id,
            "redirect_uri": self._redirect_uri,
            "response_type": "code",
            "scope": " ".join(sorted(scopes)),
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)

    def exchange_code(self, code: str, verifier: str) -> dict[str, Any]:
        return self._token_request(
            {
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": self._redirect_uri,
                "grant_type": "authorization_code",
            }
        )

    def refresh(self, refresh_token: str) -> dict[str, Any]:
        return self._token_request({"refresh_token": refresh_token, "grant_type": "refresh_token"})

    def revoke(self, token: str) -> None:
        try:
            response = self._client.post(
                "https://oauth2.googleapis.com/revoke", data={"token": token}
            )
            response.raise_for_status()
        except httpx.HTTPError:
            raise CalendarProviderError("google_revoke_failed") from None

    def _token_request(self, data: dict[str, str]) -> dict[str, Any]:
        try:
            response = self._client.post(
                "https://oauth2.googleapis.com/token",
                data={**data, "client_id": self._client_id, "client_secret": self._client_secret},
            )
            response.raise_for_status()
            payload = response.json()
            if (
                not isinstance(payload, dict)
                or not isinstance(payload.get("access_token"), str)
                or not payload["access_token"]
            ):
                raise ValueError("invalid token response")
            return payload
        except (httpx.HTTPError, ValueError):
            raise CalendarProviderError("google_token_request_failed") from None


def new_pkce_pair() -> tuple[str, str]:
    import base64
    import hashlib
    import secrets

    verifier = secrets.token_urlsafe(64)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .rstrip(b"=")
        .decode("ascii")
    )
    return verifier, challenge
