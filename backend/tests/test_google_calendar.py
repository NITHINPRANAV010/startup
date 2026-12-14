from datetime import UTC, datetime, timedelta

import httpx
import pytest
from cryptography.fernet import Fernet

from aster_backend.google_calendar import (
    REQUIRED_SCOPES,
    CalendarProviderError,
    GoogleCalendarClient,
    decrypt_tokens,
    encrypt_tokens,
    interval_available,
    require_scopes,
)


def test_encrypted_tokens_require_correct_key():
    key = Fernet.generate_key().decode()
    ciphertext = encrypt_tokens(key, {"refresh_token": "example-only"})
    assert b"example-only" not in ciphertext
    assert decrypt_tokens(key, ciphertext) == {"refresh_token": "example-only"}
    with pytest.raises(CalendarProviderError, match="token_decryption_failed"):
        decrypt_tokens(Fernet.generate_key().decode(), ciphertext)


def test_scope_checks_reject_partial_grants():
    require_scopes(REQUIRED_SCOPES)
    with pytest.raises(CalendarProviderError, match="calendar_scope_missing"):
        require_scopes(set())


def test_availability_handles_offsets_boundaries_and_invalid_intervals():
    start = datetime.fromisoformat("2026-12-14T18:00:00+05:30")
    end = start + timedelta(minutes=30)
    assert interval_available(
        start, end, [{"start": "2026-12-14T13:00:00Z", "end": "2026-12-14T13:30:00Z"}]
    )
    assert not interval_available(
        start, end, [{"start": "2026-12-14T12:45:00Z", "end": "2026-12-14T13:15:00Z"}]
    )
    with pytest.raises(CalendarProviderError):
        interval_available(start, end, [{"start": "invalid", "end": "invalid"}])
    with pytest.raises(ValueError):
        interval_available(datetime(2026, 12, 14), datetime(2026, 12, 15), [])


def test_google_freebusy_failure_is_sanitized():
    def handler(request):
        return httpx.Response(403, json={"error": "provider failure"})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = GoogleCalendarClient("secret-test-token", client=client)
    with pytest.raises(CalendarProviderError, match="calendar_availability_failed") as error:
        provider.free_busy(datetime.now(UTC), datetime.now(UTC) + timedelta(hours=1))
    assert "secret-test-token" not in str(error.value)


def test_google_freebusy_success_and_calendar_errors():
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json={"calendars": {"primary": {"busy": []}}})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = GoogleCalendarClient("sample-token", client=client)
    start = datetime(2026, 12, 14, 12, 0, tzinfo=UTC)
    assert provider.free_busy(start, start + timedelta(minutes=30)) == []
    assert calls[0].url.path == "/calendar/v3/freeBusy"

    invalid = httpx.Client(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(
                200, json={"calendars": {"primary": {"errors": [{"reason": "notFound"}]}}}
            )
        )
    )
    with pytest.raises(CalendarProviderError, match="calendar_availability_failed"):
        GoogleCalendarClient("sample-token", client=invalid).free_busy(
            start, start + timedelta(minutes=30)
        )


def test_oauth_pkce_and_token_exchange_without_secret_leaks():
    from urllib.parse import parse_qs, urlsplit

    from aster_backend.google_calendar import GoogleOAuthClient, new_pkce_pair

    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"access_token": "fake-access"})

    http = httpx.Client(transport=httpx.MockTransport(handler))
    oauth = GoogleOAuthClient(
        "public-client", "secret-client", "http://localhost/callback", client=http
    )
    verifier, challenge = new_pkce_pair()
    url = oauth.authorization_url("random-state", challenge)
    query = parse_qs(urlsplit(url).query)
    assert query["state"] == ["random-state"]
    assert query["code_challenge"] == [challenge]
    assert query["code_challenge_method"] == ["S256"]
    assert "secret-client" not in url and verifier not in url
    assert oauth.exchange_code("fake-code", verifier)["access_token"] == "fake-access"
    assert oauth.refresh("fake-refresh")["access_token"] == "fake-access"
    oauth.revoke("fake-refresh")
    assert len(seen) == 3


def test_oauth_provider_errors_are_sanitized():
    from aster_backend.google_calendar import GoogleOAuthClient

    http = httpx.Client(transport=httpx.MockTransport(lambda _: httpx.Response(400, text="bad")))
    oauth = GoogleOAuthClient(
        "public-client", "private-client-secret", "http://localhost/callback", client=http
    )
    with pytest.raises(CalendarProviderError, match="google_token_request_failed") as error:
        oauth.exchange_code("private-code", "private-verifier")
    assert "private" not in str(error.value)
    with pytest.raises(CalendarProviderError, match="google_revoke_failed"):
        oauth.revoke("private-refresh")
