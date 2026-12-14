"""Backend-owned Google OAuth connection; external actions remain separate."""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from aster_backend.auth import Actor, require_actor
from aster_backend.db import get_session
from aster_backend.gmail import GMAIL_REQUIRED_SCOPES
from aster_backend.google_calendar import (
    CalendarProviderError,
    GoogleOAuthClient,
    decrypt_tokens,
    encrypt_tokens,
    new_pkce_pair,
    require_scopes,
)
from aster_backend.models import (
    GoogleCalendarConnectionRecord,
    GoogleGmailConnectionRecord,
    GoogleOAuthStateRecord,
    UserPreferenceRecord,
)
from aster_backend.schemas import GmailConsentRequest

router = APIRouter(prefix="/api/v1/integrations/google")
gmail_router = APIRouter(prefix="/api/v1/integrations/gmail")


def oauth_client(settings, integration: str = "calendar"):
    if integration == "gmail":
        values = (
            settings.google_gmail_oauth_client_id,
            settings.google_gmail_oauth_client_secret,
            settings.google_gmail_oauth_redirect_uri,
            settings.oauth_token_encryption_key,
        )
        expected_path = "/api/v1/integrations/gmail/callback"
    elif integration == "calendar":
        values = (
            settings.google_oauth_client_id,
            settings.google_oauth_client_secret,
            settings.google_oauth_redirect_uri,
            settings.oauth_token_encryption_key,
        )
        expected_path = "/api/v1/integrations/google/callback"
    else:
        raise HTTPException(503, detail={"code": "google_integration_not_supported"})
    if not all(values):
        raise HTTPException(503, detail={"code": "google_oauth_not_configured"})
    uri = urlsplit(values[2])
    if not (
        uri.scheme == "https"
        or (uri.scheme == "http" and uri.hostname in {"localhost", "127.0.0.1", "::1"})
    ):
        raise HTTPException(503, detail={"code": "google_oauth_invalid_redirect"})
    if uri.path != expected_path or uri.query or uri.fragment or uri.username:
        raise HTTPException(503, detail={"code": "google_oauth_invalid_redirect"})
    return GoogleOAuthClient(
        values[0],
        values[1],
        values[2],
    )


@router.get("/status")
def status(actor: Actor = Depends(require_actor), session: Session = Depends(get_session)):
    connection = session.get(GoogleCalendarConnectionRecord, actor.user_id)
    return {
        "connected": connection is not None,
        "granted_scopes": connection.granted_scopes if connection else [],
    }


@router.post("/authorize")
def authorize(
    request: Request, actor: Actor = Depends(require_actor), session: Session = Depends(get_session)
):
    if "agent:use" not in actor.permissions:
        raise HTTPException(403, detail={"code": "agent_permission_required"})
    settings = request.app.state.settings
    client = oauth_client(settings)
    state = secrets.token_urlsafe(32)
    verifier, challenge = new_pkce_pair()
    session.add(
        GoogleOAuthStateRecord(
            state_hash=hashlib.sha256(state.encode()).hexdigest(),
            user_id=actor.user_id,
            encrypted_verifier=encrypt_tokens(
                settings.oauth_token_encryption_key, {"verifier": verifier}
            ),
            integration="calendar",
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
    )
    session.commit()
    return {"authorization_url": client.authorization_url(state, challenge)}


@router.get("/callback", response_class=HTMLResponse)
def callback(request: Request, state: str = "", code: str = "", error: str = ""):
    if not state or len(state) > 256:
        return HTMLResponse("Authorization failed. Return to Aster and try again.", status_code=400)
    settings = request.app.state.settings
    client = oauth_client(settings)
    state_hash = hashlib.sha256(state.encode()).hexdigest()
    with request.app.state.session_factory() as session:
        session.info["is_admin"] = True
        pending = session.scalar(
            select(GoogleOAuthStateRecord)
            .where(
                GoogleOAuthStateRecord.state_hash == state_hash,
                GoogleOAuthStateRecord.integration == "calendar",
            )
            .with_for_update()
        )
        if pending is None:
            return HTMLResponse(
                "Authorization expired or was already used. Return to Aster.", status_code=400
            )
        user_id, verifier_cipher, expires_at = (
            pending.user_id,
            pending.encrypted_verifier,
            pending.expires_at,
        )
        session.delete(pending)
        session.commit()
    expiry = (
        expires_at.replace(tzinfo=UTC) if expires_at.tzinfo is None else expires_at.astimezone(UTC)
    )
    if expiry <= datetime.now(UTC) or error or not code:
        return HTMLResponse(
            "Authorization was declined or expired. Return to Aster.", status_code=400
        )
    try:
        verifier = decrypt_tokens(settings.oauth_token_encryption_key, verifier_cipher)["verifier"]
        tokens = client.exchange_code(code, verifier)
        tokens["expires_at"] = (
            datetime.now(UTC) + timedelta(seconds=int(tokens.get("expires_in", 0)))
        ).isoformat()
        scopes = set(tokens.get("scope", "").split())
        require_scopes(scopes)
        if not tokens.get("refresh_token"):
            raise CalendarProviderError("google_refresh_token_missing")
        with request.app.state.session_factory() as session:
            session.info["actor_id"] = user_id
            connection = session.get(GoogleCalendarConnectionRecord, user_id)
            encrypted = encrypt_tokens(settings.oauth_token_encryption_key, tokens)
            if connection is None:
                session.add(
                    GoogleCalendarConnectionRecord(
                        user_id=user_id, encrypted_tokens=encrypted, granted_scopes=sorted(scopes)
                    )
                )
            else:
                connection.encrypted_tokens = encrypted
                connection.granted_scopes = sorted(scopes)
            session.commit()
    except (AttributeError, CalendarProviderError, KeyError, ValueError, TypeError):
        return HTMLResponse(
            "Google connection failed. Return to Aster and try again.", status_code=400
        )
    return HTMLResponse(
        "Google Calendar connected. You may close this window and return to Aster.",
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )


@router.post("/disconnect")
def disconnect(
    request: Request, actor: Actor = Depends(require_actor), session: Session = Depends(get_session)
):
    settings = request.app.state.settings
    client = oauth_client(settings)
    connection = session.get(GoogleCalendarConnectionRecord, actor.user_id)
    if connection is None:
        return {"connected": False}
    try:
        tokens = decrypt_tokens(settings.oauth_token_encryption_key, connection.encrypted_tokens)
        token = tokens.get("refresh_token") or tokens.get("access_token")
        if not token:
            raise CalendarProviderError("google_token_missing")
        client.revoke(token)
    except CalendarProviderError:
        raise HTTPException(502, detail={"code": "google_disconnect_failed"}) from None
    session.delete(connection)
    session.commit()
    return {"connected": False}


@gmail_router.get("/status")
def gmail_status(
    request: Request, actor: Actor = Depends(require_actor), session: Session = Depends(get_session)
):
    connection = session.get(GoogleGmailConnectionRecord, actor.user_id)
    access_consent = session.scalar(
        select(UserPreferenceRecord).where(
            UserPreferenceRecord.user_id == actor.user_id,
            UserPreferenceRecord.key == "gmail_access_consent",
        )
    )
    ai_consent = session.scalar(
        select(UserPreferenceRecord).where(
            UserPreferenceRecord.user_id == actor.user_id,
            UserPreferenceRecord.key == "gmail_ai_processing",
        )
    )
    return {
        "connected": connection is not None,
        "granted_scopes": connection.granted_scopes if connection else [],
        "authorization_configured": bool(
            request.app.state.settings.google_gmail_oauth_client_id
            and request.app.state.settings.google_gmail_oauth_client_secret
            and request.app.state.settings.google_gmail_oauth_redirect_uri
            and request.app.state.settings.oauth_token_encryption_key
        ),
        "access_consent": bool(access_consent and access_consent.value.get("enabled")),
        "content_processing_available": bool(
            request.app.state.settings.gmail_content_to_gemini_enabled
            and (
                request.app.state.settings.gmail_synthetic_test_only
                or (
                    request.app.state.settings.gmail_restricted_data_policy_confirmed
                    and request.app.state.settings.gmail_allow_real_content_to_gemini
                )
            )
        ),
        "ai_processing_consent": bool(ai_consent and ai_consent.value.get("enabled")),
        "ai_processing_enabled": bool(
            request.app.state.settings.gmail_content_to_gemini_enabled
            and access_consent
            and access_consent.value.get("enabled")
            and ai_consent
            and ai_consent.value.get("enabled")
            and (
                request.app.state.settings.gmail_synthetic_test_only
                or (
                    request.app.state.settings.gmail_restricted_data_policy_confirmed
                    and request.app.state.settings.gmail_allow_real_content_to_gemini
                )
            )
        ),
        "synthetic_test_only": request.app.state.settings.gmail_synthetic_test_only,
        "synthetic_test_label": request.app.state.settings.gmail_synthetic_test_label
        if request.app.state.settings.gmail_synthetic_test_only
        else None,
        "synthetic_test_marker": request.app.state.settings.gmail_synthetic_test_marker
        if request.app.state.settings.gmail_synthetic_test_only
        else None,
    }


@gmail_router.post("/consent")
def gmail_consent(
    body: GmailConsentRequest,
    request: Request,
    actor: Actor = Depends(require_actor),
    session: Session = Depends(get_session),
):
    settings = request.app.state.settings
    if body.ai_processing and not body.access:
        raise HTTPException(422, detail={"code": "gmail_access_consent_required"})
    if body.ai_processing and not settings.gmail_content_to_gemini_enabled:
        raise HTTPException(409, detail={"code": "gmail_ai_processing_disabled"})
    for key, enabled in (
        ("gmail_access_consent", body.access),
        ("gmail_ai_processing", body.ai_processing),
    ):
        row = session.scalar(
            select(UserPreferenceRecord).where(
                UserPreferenceRecord.user_id == actor.user_id, UserPreferenceRecord.key == key
            )
        )
        if row is None:
            row = UserPreferenceRecord(user_id=actor.user_id, key=key, value={})
            session.add(row)
        row.value = {"enabled": enabled, "policy_version": "2026-12-14"}
    session.commit()
    return {
        "access_consent": body.access,
        "ai_processing_consent": body.ai_processing,
    }


@gmail_router.post("/authorize")
def gmail_authorize(
    request: Request, actor: Actor = Depends(require_actor), session: Session = Depends(get_session)
):
    if "agent:use" not in actor.permissions:
        raise HTTPException(403, detail={"code": "agent_permission_required"})
    consent = session.scalar(
        select(UserPreferenceRecord).where(
            UserPreferenceRecord.user_id == actor.user_id,
            UserPreferenceRecord.key == "gmail_access_consent",
        )
    )
    if consent is None or not consent.value.get("enabled"):
        raise HTTPException(428, detail={"code": "gmail_access_consent_required"})
    settings = request.app.state.settings
    client = oauth_client(settings, "gmail")
    state = secrets.token_urlsafe(32)
    verifier, challenge = new_pkce_pair()
    session.add(
        GoogleOAuthStateRecord(
            state_hash=hashlib.sha256(state.encode()).hexdigest(),
            user_id=actor.user_id,
            integration="gmail",
            encrypted_verifier=encrypt_tokens(
                settings.oauth_token_encryption_key, {"verifier": verifier}
            ),
            expires_at=datetime.now(UTC) + timedelta(minutes=10),
        )
    )
    session.commit()
    return {"authorization_url": client.authorization_url(state, challenge, GMAIL_REQUIRED_SCOPES)}


@gmail_router.get("/callback", response_class=HTMLResponse)
def gmail_callback(request: Request, state: str = "", code: str = "", error: str = ""):
    return _complete_google_callback(
        request, state, code, error, integration="gmail", required_scopes=GMAIL_REQUIRED_SCOPES
    )


@gmail_router.post("/disconnect")
def gmail_disconnect(
    request: Request, actor: Actor = Depends(require_actor), session: Session = Depends(get_session)
):
    connection = session.get(GoogleGmailConnectionRecord, actor.user_id)
    if connection is None:
        return {"connected": False}
    client = oauth_client(request.app.state.settings, "gmail")
    try:
        tokens = decrypt_tokens(
            request.app.state.settings.oauth_token_encryption_key, connection.encrypted_tokens
        )
        token = tokens.get("refresh_token") or tokens.get("access_token")
        if not token:
            raise CalendarProviderError("google_token_missing")
        client.revoke(token)
    except CalendarProviderError:
        raise HTTPException(502, detail={"code": "gmail_disconnect_failed"}) from None
    session.delete(connection)
    for key in ("gmail_access_consent", "gmail_ai_processing"):
        row = session.scalar(
            select(UserPreferenceRecord).where(
                UserPreferenceRecord.user_id == actor.user_id, UserPreferenceRecord.key == key
            )
        )
        if row is not None:
            session.delete(row)
    session.commit()
    return {"connected": False}


def _complete_google_callback(
    request: Request,
    state: str,
    code: str,
    error: str,
    *,
    integration: str,
    required_scopes: frozenset[str],
):
    if not state or len(state) > 256:
        return HTMLResponse("Authorization failed. Return to Aster and try again.", status_code=400)
    settings = request.app.state.settings
    client = oauth_client(settings, integration)
    state_hash = hashlib.sha256(state.encode()).hexdigest()
    with request.app.state.session_factory() as session:
        session.info["is_admin"] = True
        pending = session.scalar(
            select(GoogleOAuthStateRecord)
            .where(
                GoogleOAuthStateRecord.state_hash == state_hash,
                GoogleOAuthStateRecord.integration == integration,
            )
            .with_for_update()
        )
        if pending is None:
            return HTMLResponse(
                "Authorization expired or was already used. Return to Aster.", status_code=400
            )
        user_id, verifier_cipher, expires_at = (
            pending.user_id,
            pending.encrypted_verifier,
            pending.expires_at,
        )
        session.delete(pending)
        session.commit()
    expiry = (
        expires_at.replace(tzinfo=UTC) if expires_at.tzinfo is None else expires_at.astimezone(UTC)
    )
    if expiry <= datetime.now(UTC) or error or not code:
        return HTMLResponse(
            "Authorization was declined or expired. Return to Aster.", status_code=400
        )
    try:
        verifier = decrypt_tokens(settings.oauth_token_encryption_key, verifier_cipher)["verifier"]
        tokens = client.exchange_code(code, verifier)
        tokens["expires_at"] = (
            datetime.now(UTC) + timedelta(seconds=int(tokens.get("expires_in", 0)))
        ).isoformat()
        scopes = set(tokens.get("scope", "").split())
        require_scopes(scopes, required_scopes, error_code=f"{integration}_scope_missing")
        if not tokens.get("refresh_token"):
            raise CalendarProviderError("google_refresh_token_missing")
        model = (
            GoogleGmailConnectionRecord
            if integration == "gmail"
            else GoogleCalendarConnectionRecord
        )
        with request.app.state.session_factory() as session:
            session.info["actor_id"] = user_id
            connection = session.get(model, user_id)
            encrypted = encrypt_tokens(settings.oauth_token_encryption_key, tokens)
            if connection is None:
                session.add(
                    model(
                        user_id=user_id, encrypted_tokens=encrypted, granted_scopes=sorted(scopes)
                    )
                )
            else:
                connection.encrypted_tokens = encrypted
                connection.granted_scopes = sorted(scopes)
            session.commit()
    except (AttributeError, CalendarProviderError, KeyError, ValueError, TypeError):
        return HTMLResponse(
            "Google connection failed. Return to Aster and try again.", status_code=400
        )
    provider = "Gmail" if integration == "gmail" else "Calendar"
    return HTMLResponse(
        f"Google {provider} connected. You may close this window and return to Aster.",
        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"},
    )
