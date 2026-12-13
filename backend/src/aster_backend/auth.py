import hmac
from dataclasses import dataclass
from functools import lru_cache

import httpx
import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jwt import PyJWKClient

from aster_backend.config import Settings, get_settings

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Actor:
    user_id: str
    permissions: frozenset[str]


@lru_cache(maxsize=8)
def _jwks_client(url: str) -> PyJWKClient:
    return PyJWKClient(url, cache_jwk_set=True, lifespan=600, timeout=5)


def _verify_supabase_token(token: str, settings: Settings) -> Actor:
    api_key = settings.supabase_api_key
    if not settings.supabase_url or not api_key:
        raise HTTPException(status_code=503, detail={"code": "auth_not_configured"})
    issuer = settings.supabase_url.rstrip("/") + "/auth/v1"
    try:
        algorithm = jwt.get_unverified_header(token).get("alg")
        if algorithm in {"ES256", "RS256", "EdDSA"}:
            key = (
                _jwks_client(issuer + "/.well-known/jwks.json").get_signing_key_from_jwt(token).key
            )
            claims = jwt.decode(
                token,
                key,
                algorithms=[algorithm],
                audience="authenticated",
                issuer=issuer,
                options={"require": ["exp", "sub", "iss"]},
            )
        elif algorithm == "HS256":
            # Supabase recommends server-side user validation for legacy shared-secret JWTs.
            response = httpx.get(
                settings.supabase_url.rstrip("/") + "/auth/v1/user",
                headers={"apikey": api_key, "Authorization": f"Bearer {token}"},
                timeout=5,
            )
            response.raise_for_status()
            user = response.json()
            claims = {"sub": user["id"], "app_metadata": user.get("app_metadata", {})}
        else:
            raise ValueError("Unsupported JWT signing algorithm")
    except (jwt.PyJWTError, httpx.HTTPError, KeyError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail={"code": "invalid_token"}
        ) from exc
    user_id = claims.get("sub")
    if not isinstance(user_id, str) or not user_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail={"code": "invalid_identity"}
        )
    app_metadata = claims.get("app_metadata") or {}
    granted = app_metadata.get("permissions", []) if isinstance(app_metadata, dict) else []
    permissions = {"agent:use", *(value for value in granted if isinstance(value, str))}
    return Actor(user_id=user_id, permissions=frozenset(permissions))


def authenticate_token(token: str, settings: Settings | None = None) -> Actor:
    settings = settings or get_settings()
    if settings.app_env in {"development", "test"} and settings.dev_auth_token:
        if hmac.compare_digest(token, settings.dev_auth_token):
            return Actor(
                user_id=settings.dev_user_id,
                permissions=frozenset(
                    {
                        "agent:use",
                        "calendar:read",
                        "calendar:write",
                        "email:draft",
                        "reminders:write",
                        "devices:read",
                        "devices:control",
                    }
                ),
            )
    return _verify_supabase_token(token, settings)


def require_actor(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> Actor:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=401, detail={"code": "unauthorized"}, headers={"WWW-Authenticate": "Bearer"}
        )
    actor = authenticate_token(credentials.credentials, request.app.state.settings)
    request.state.actor_id = actor.user_id
    return actor
