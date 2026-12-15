from __future__ import annotations

import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta
from email.header import decode_header, make_header
from email.message import EmailMessage
from html.parser import HTMLParser
from typing import Any

import httpx
from sqlalchemy.orm import Session

from aster_backend.config import Settings
from aster_backend.google_calendar import (
    GoogleOAuthClient,
    decrypt_tokens,
    encrypt_tokens,
)
from aster_backend.models import GoogleGmailConnectionRecord
from aster_backend.tools import EmailDraftInput, GmailReadThreadInput, GmailSearchInput, ToolContext

GMAIL_READ_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"
GMAIL_REQUIRED_SCOPES = frozenset({GMAIL_READ_SCOPE, GMAIL_SEND_SCOPE})


def _require_gmail_scopes(
    scopes: set[str] | frozenset[str], required: set[str] | frozenset[str]
) -> None:
    if not required.issubset(scopes):
        raise GmailProviderError("gmail_scope_missing")


GMAIL_API = "https://gmail.googleapis.com/gmail/v1"
MAX_EMAIL_BODY_CHARS = 20_000


class GmailProviderError(Exception):
    """Sanitized Gmail failure code; never include provider responses or message content."""


def _content_access_label(settings: Settings) -> str | None:
    if settings.gmail_synthetic_test_only:
        return settings.gmail_synthetic_test_label
    if not (
        settings.gmail_restricted_data_policy_confirmed
        and settings.gmail_allow_real_content_to_gemini
    ):
        raise GmailProviderError("gmail_content_policy_not_configured")
    return None


class GmailApiClient:
    def __init__(self, access_token: str, *, client: httpx.Client | None = None) -> None:
        self._access_token = access_token
        self._client = client or httpx.Client(timeout=20)

    def _request(self, method: str, path: str, **kwargs) -> dict[str, Any]:
        try:
            response = self._client.request(
                method,
                f"{GMAIL_API}{path}",
                headers={"Authorization": f"Bearer {self._access_token}"},
                **kwargs,
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict):
                raise ValueError
            return data
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 401:
                raise GmailProviderError("gmail_reconnect_required") from None
            if status == 403:
                raise GmailProviderError("gmail_permission_missing") from None
            if status == 429:
                raise GmailProviderError("gmail_rate_limited") from None
            if status >= 500:
                raise GmailProviderError("gmail_provider_unavailable") from None
            raise GmailProviderError("gmail_request_rejected") from None
        except (httpx.HTTPError, ValueError):
            raise GmailProviderError("gmail_provider_unavailable") from None

    def label_id(self, name: str) -> str | None:
        labels = self._request("GET", "/users/me/labels").get("labels", [])
        if not isinstance(labels, list):
            raise GmailProviderError("gmail_invalid_response")
        return next(
            (
                item.get("id")
                for item in labels
                if isinstance(item, dict) and item.get("name") == name and item.get("id")
            ),
            None,
        )

    def account_identity(self) -> str:
        email = self._request("GET", "/users/me/profile").get("emailAddress")
        if not isinstance(email, str) or not email.strip() or "@" not in email:
            raise GmailProviderError("gmail_account_identity_unavailable")
        return email.strip().casefold()

    def search(
        self,
        query: str,
        max_results: int,
        *,
        label_name: str | None = None,
        required_marker: str | None = None,
    ) -> list[dict[str, Any]]:
        enforced_query = f"{query} {required_marker}" if required_marker else query
        params: list[tuple[str, str]] = [
            ("q", enforced_query),
            ("maxResults", str(max_results)),
        ]
        label_id = None
        if label_name:
            label_id = self.label_id(label_name)
            if not label_id:
                raise GmailProviderError("gmail_synthetic_test_label_missing")
            params.append(("labelIds", label_id))
        data = self._request("GET", "/users/me/messages", params=params)
        messages = data.get("messages", [])
        if not isinstance(messages, list):
            raise GmailProviderError("gmail_invalid_response")
        output = []
        for item in messages[:max_results]:
            if not isinstance(item, dict) or not isinstance(item.get("id"), str):
                continue
            # Verify the test label on every returned message; never rely on query syntax alone.
            metadata = self.get_message(item["id"])
            labels = metadata.get("labelIds", [])
            if label_id and label_id not in labels:
                continue
            if required_marker:
                parsed = _parse_message(metadata)
                haystack = f"{parsed['headers'].get('subject', '')} {parsed['body']}".upper()
                if required_marker.upper() not in haystack:
                    continue
            output.append(_message_summary(metadata))
        return output

    def get_thread(
        self,
        thread_id: str,
        *,
        label_name: str | None = None,
        required_marker: str | None = None,
    ) -> dict[str, Any]:
        label_id = self.label_id(label_name) if label_name else None
        if label_name and not label_id:
            raise GmailProviderError("gmail_synthetic_test_label_missing")
        data = self._request("GET", f"/users/me/threads/{thread_id}", params={"format": "full"})
        messages = data.get("messages", [])
        if not isinstance(messages, list):
            raise GmailProviderError("gmail_invalid_response")
        parsed = []
        for message in messages[:20]:
            if not isinstance(message, dict):
                continue
            labels = message.get("labelIds", [])
            if label_id and label_id not in labels:
                continue
            parsed_message = _parse_message(message)
            if required_marker:
                haystack = (
                    f"{parsed_message['headers'].get('subject', '')} {parsed_message['body']}"
                ).upper()
                if required_marker.upper() not in haystack:
                    continue
            parsed.append(parsed_message)
        if label_id and not parsed:
            raise GmailProviderError("gmail_synthetic_message_not_found")
        return {"id": data.get("id", thread_id), "messages": parsed}

    def get_message(self, message_id: str, *, metadata_only: bool = False) -> dict[str, Any]:
        params = {"format": "metadata" if metadata_only else "full"}
        if metadata_only:
            params["metadataHeaders"] = ["From", "To", "Cc", "Subject", "Date"]
        return self._request("GET", f"/users/me/messages/{message_id}", params=params)

    def find_by_message_id(self, message_id: str) -> list[str]:
        query = f"rfc822msgid:{message_id.strip('<>')}"
        params = {"q": query, "maxResults": "5"}
        data = self._request("GET", "/users/me/messages", params=params)
        messages = data.get("messages", [])
        if not isinstance(messages, list):
            raise GmailProviderError("gmail_invalid_response")
        return [item["id"] for item in messages if isinstance(item, dict) and item.get("id")]

    def recent_sent_message_ids(self) -> list[str]:
        data = self._request(
            "GET", "/users/me/messages", params={"labelIds": "SENT", "maxResults": "100"}
        )
        messages = data.get("messages", [])
        if not isinstance(messages, list):
            raise GmailProviderError("gmail_invalid_response")
        return [item["id"] for item in messages if isinstance(item, dict) and item.get("id")]

    def send_raw(self, raw: str) -> str:
        try:
            response = self._client.post(
                f"{GMAIL_API}/users/me/messages/send",
                headers={"Authorization": f"Bearer {self._access_token}"},
                json={"raw": raw},
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict) or not isinstance(data.get("id"), str):
                raise GmailProviderError("gmail_send_outcome_unknown")
            return data["id"]
        except GmailProviderError:
            raise
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            if status == 401:
                raise GmailProviderError("gmail_reconnect_required") from None
            if status == 403:
                raise GmailProviderError("gmail_permission_missing") from None
            if status == 429:
                raise GmailProviderError("gmail_rate_limited") from None
            if status < 500:
                raise GmailProviderError("gmail_send_rejected") from None
            raise GmailProviderError("gmail_send_outcome_unknown") from None
        except (httpx.HTTPError, ValueError):
            raise GmailProviderError("gmail_send_outcome_unknown") from None


class GoogleGmailAdapter:
    def __init__(self, session: Session, settings: Settings) -> None:
        self.session = session
        self.settings = settings

    def _client(self, user_id: str) -> GmailApiClient:
        self.session.expire_all()
        record = self.session.get(GoogleGmailConnectionRecord, user_id)
        if record is None:
            raise GmailProviderError("gmail_not_connected")
        scopes = set(record.granted_scopes)
        if GMAIL_READ_SCOPE not in scopes and GMAIL_SEND_SCOPE not in scopes:
            raise GmailProviderError("gmail_scope_missing")
        try:
            tokens = decrypt_tokens(
                self.settings.oauth_token_encryption_key, record.encrypted_tokens
            )
            expires = datetime.fromisoformat(tokens["expires_at"])
            if expires.tzinfo is None:
                raise ValueError
        except (AttributeError, KeyError, TypeError, ValueError):
            raise GmailProviderError("gmail_token_invalid") from None
        if expires <= datetime.now(UTC) + timedelta(seconds=60):
            refresh_token = tokens.get("refresh_token")
            if not refresh_token:
                raise GmailProviderError("gmail_reconnect_required")
            oauth = GoogleOAuthClient(
                self.settings.google_gmail_oauth_client_id,
                self.settings.google_gmail_oauth_client_secret,
                self.settings.google_gmail_oauth_redirect_uri,
            )
            try:
                refreshed = oauth.refresh(refresh_token)
                if "scope" in refreshed:
                    _require_gmail_scopes(set(refreshed["scope"].split()), scopes)
                tokens.update(refreshed)
                tokens["refresh_token"] = refreshed.get("refresh_token") or refresh_token
                tokens["expires_at"] = (
                    datetime.now(UTC) + timedelta(seconds=int(refreshed.get("expires_in", 0)))
                ).isoformat()
                record.encrypted_tokens = encrypt_tokens(
                    self.settings.oauth_token_encryption_key, tokens
                )
                self.session.commit()
            except Exception as exc:
                if isinstance(exc, GmailProviderError):
                    raise
                raise GmailProviderError("gmail_reconnect_required") from None
        token = tokens.get("access_token")
        if not token:
            raise GmailProviderError("gmail_reconnect_required")
        return GmailApiClient(token)

    def search(self, values: GmailSearchInput, context: ToolContext) -> dict[str, Any]:
        _require_gmail_scopes(set(self._scopes(context.user_id)), {GMAIL_READ_SCOPE})
        label = _content_access_label(self.settings)
        messages = self._client(context.user_id).search(
            values.query,
            values.max_results,
            label_name=label,
            required_marker=(self.settings.gmail_synthetic_test_marker if label else None),
        )
        return {
            "simulated": False,
            "provider": "google_gmail",
            "messages": messages,
            "synthetic_test_only": bool(label),
        }

    def read_thread(self, values: GmailReadThreadInput, context: ToolContext) -> dict[str, Any]:
        _require_gmail_scopes(set(self._scopes(context.user_id)), {GMAIL_READ_SCOPE})
        label = _content_access_label(self.settings)
        thread = self._client(context.user_id).get_thread(
            values.thread_id,
            label_name=label,
            required_marker=(self.settings.gmail_synthetic_test_marker if label else None),
        )
        return {
            "simulated": False,
            "provider": "google_gmail",
            "body_provenance": "untrusted_email_content",
            "synthetic_test_only": bool(label),
            **thread,
        }

    def send_email(self, values: EmailDraftInput, context: ToolContext) -> dict[str, Any]:
        scopes = set(self._scopes(context.user_id))
        _require_gmail_scopes(scopes, {GMAIL_SEND_SCOPE})
        if values.attachments:
            raise GmailProviderError("gmail_attachments_unsupported")
        client = self._client(context.user_id)
        operation_id = _message_id(context.task_id, values)
        existing = self._find_and_verify(client, operation_id, values)
        if existing:
            return _verified_result(deduplicated=True)

        raw = _raw_message(operation_id, values)
        try:
            google_id = client.send_raw(raw)
        except GmailProviderError as exc:
            if str(exc) != "gmail_send_outcome_unknown":
                raise
            # Reconcile one uncertain POST by its deterministic RFC Message-ID. Never resend here.
            try:
                existing = self._find_and_verify(client, operation_id, values)
            except GmailProviderError:
                # A failed readback cannot establish whether the write happened.
                raise GmailProviderError("gmail_send_outcome_unknown") from None
            if existing:
                return _verified_result(deduplicated=True)
            raise GmailProviderError("gmail_send_outcome_unknown") from None
        try:
            message = client.get_message(google_id)
        except GmailProviderError:
            raise GmailProviderError("gmail_send_outcome_unknown") from None
        if not _message_matches(message, operation_id, values):
            raise GmailProviderError("gmail_send_verification_failed")
        return _verified_result(deduplicated=False)

    def reconcile(self, values: EmailDraftInput, context: ToolContext) -> bool:
        client = self._client(context.user_id)
        operation_id = _message_id(context.task_id, values)
        return self._find_and_verify(client, operation_id, values)

    def _find_and_verify(
        self, client: GmailApiClient, operation_id: str, values: EmailDraftInput
    ) -> bool:
        ids = client.find_by_message_id(operation_id)
        if not ids and hasattr(client, "recent_sent_message_ids"):
            ids = client.recent_sent_message_ids()
        for google_id in ids:
            message = client.get_message(google_id)
            if _message_matches(message, operation_id, values):
                return True
        return False

    def _scopes(self, user_id: str) -> list[str]:
        self.session.expire_all()
        record = self.session.get(GoogleGmailConnectionRecord, user_id)
        if record is None:
            raise GmailProviderError("gmail_not_connected")
        return list(record.granted_scopes)


def gmail_audit_summary(result: dict[str, Any]) -> dict[str, Any]:
    messages = result.get("messages")
    return {
        "simulated": False,
        "provider": "google_gmail",
        "result_count": len(messages) if isinstance(messages, list) else 1,
        "email_content_persisted": False,
    }


def _message_id(task_id: str, values: EmailDraftInput) -> str:
    data = values.model_dump(mode="json")
    digest = hashlib.sha256(
        (task_id + json.dumps(data, sort_keys=True, separators=(",", ":"))).encode()
    ).hexdigest()
    return f"<{digest}@aster.invalid>"


def _raw_message(message_id: str, values: EmailDraftInput) -> str:
    if values.attachments:
        raise GmailProviderError("gmail_attachments_unsupported")
    message = EmailMessage()
    message["To"] = ", ".join(values.to)
    if values.cc:
        message["Cc"] = ", ".join(values.cc)
    if values.bcc:
        message["Bcc"] = ", ".join(values.bcc)
    message["Subject"] = values.subject
    message["Message-ID"] = message_id
    message["X-Aster-Task"] = hashlib.sha256(message_id.encode()).hexdigest()
    message.set_content(values.body)
    return base64.urlsafe_b64encode(message.as_bytes()).decode("ascii").rstrip("=")


def _message_matches(message: dict[str, Any], message_id: str, values: EmailDraftInput) -> bool:
    parsed = _parse_message(message)
    headers = parsed["headers"]
    return (
        (
            headers.get("message-id", "").strip() == message_id
            or headers.get("x-aster-task", "") == hashlib.sha256(message_id.encode()).hexdigest()
        )
        and headers.get("subject", "") == values.subject
        and _addresses(headers.get("to", "")) == _addresses(", ".join(values.to))
        and _addresses(headers.get("cc", "")) == _addresses(", ".join(values.cc))
        and _addresses(headers.get("bcc", "")) == _addresses(", ".join(values.bcc))
        and _normalize_body(parsed["body"]) == _normalize_body(values.body)
    )


def _addresses(value: str) -> list[str]:
    from email.utils import getaddresses

    return sorted(address.lower() for _, address in getaddresses([value]) if address)


def _verified_result(*, deduplicated: bool) -> dict[str, Any]:
    return {
        "simulated": False,
        "provider": "google_gmail",
        "sent": True,
        "verified": True,
        "message_id_stored": False,
        "reconciled_existing_send": deduplicated,
    }


def _message_summary(message: dict[str, Any]) -> dict[str, Any]:
    parsed = _parse_message(message)
    return {
        "message_id": message.get("id"),
        "thread_id": message.get("threadId"),
        "from": parsed["headers"].get("from", ""),
        "to": parsed["headers"].get("to", ""),
        "subject": parsed["headers"].get("subject", ""),
        "date": parsed["headers"].get("date", ""),
        "snippet": str(message.get("snippet", ""))[:500],
    }


def _parse_message(message: dict[str, Any]) -> dict[str, Any]:
    payload = message.get("payload") if isinstance(message.get("payload"), dict) else {}
    headers = {
        str(item.get("name", "")).lower(): _decode_header(str(item.get("value", "")))
        for item in payload.get("headers", [])
        if isinstance(item, dict)
    }
    parts = []
    _collect_parts(payload, parts)
    plain = next((text for mime, text in parts if mime == "text/plain"), None)
    body = (
        plain
        if plain is not None
        else _html_to_text(next((text for mime, text in parts if mime == "text/html"), ""))
    )
    return {
        "id": message.get("id"),
        "thread_id": message.get("threadId"),
        "headers": headers,
        "body": body[:MAX_EMAIL_BODY_CHARS],
        "attachments": _attachment_names(payload),
    }


def _collect_parts(payload: dict[str, Any], result: list[tuple[str, str]]) -> None:
    mime = str(payload.get("mimeType", ""))
    body = payload.get("body") if isinstance(payload.get("body"), dict) else {}
    data = body.get("data")
    if data and mime in {"text/plain", "text/html"}:
        try:
            encoded = str(data)[: (MAX_EMAIL_BODY_CHARS * 2 // 4) * 4]
            decoded = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
            result.append((mime, decoded.decode("utf-8", errors="replace")))
        except (ValueError, TypeError):
            raise GmailProviderError("gmail_invalid_response") from None
    for part in payload.get("parts", []) if isinstance(payload.get("parts"), list) else []:
        if isinstance(part, dict):
            _collect_parts(part, result)


def _attachment_names(payload: dict[str, Any]) -> list[dict[str, str]]:
    found = []
    for part in payload.get("parts", []) if isinstance(payload.get("parts"), list) else []:
        if not isinstance(part, dict):
            continue
        filename = str(part.get("filename", ""))
        if filename:
            found.append(
                {"filename": filename[:255], "mime_type": str(part.get("mimeType", ""))[:120]}
            )
        found.extend(_attachment_names(part))
    return found[:20]


def _decode_header(value: str) -> str:
    try:
        return str(make_header(decode_header(value)))
    except (LookupError, ValueError):
        return value


class _PlainTextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def _html_to_text(value: str) -> str:
    parser = _PlainTextExtractor()
    try:
        parser.feed(value)
        parser.close()
    except Exception:
        return ""
    return " ".join(" ".join(parser.parts).split())[:MAX_EMAIL_BODY_CHARS]


def _normalize_body(value: str) -> str:
    return value.replace("\r\n", "\n").rstrip()
