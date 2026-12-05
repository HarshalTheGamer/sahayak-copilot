import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Literal, Optional
from urllib.parse import urlparse

from fastapi import Depends, HTTPException, Header, status
from pydantic import BaseModel

from app.config import Settings, get_settings

RoleType = Literal["teller", "branch_manager"]


class SessionClaims(BaseModel):
    sub: str
    name: str
    role: RoleType
    branch_id: str
    iat: int
    exp: int
    jti: str


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(data: str) -> bytes:
    padding = "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(data + padding)


def create_session_token(
    *,
    staff_id: str,
    staff_name: str,
    role: RoleType,
    branch_id: str,
    settings: Settings,
) -> tuple[str, SessionClaims]:
    now = int(time.time())
    claims = SessionClaims(
        sub=staff_id,
        name=staff_name,
        role=role,
        branch_id=branch_id,
        iat=now,
        exp=now + settings.session_ttl_seconds,
        jti=secrets.token_hex(8),
    )
    payload_bytes = claims.model_dump_json().encode("utf-8")
    payload_b64 = _b64url_encode(payload_bytes)
    secret = settings.session_secret.get_secret_value().encode("utf-8")
    sig = hmac.new(secret, payload_b64.encode("ascii"), hashlib.sha256).digest()
    token = f"{payload_b64}.{_b64url_encode(sig)}"
    return token, claims


def verify_session_token(token: str, settings: Settings) -> SessionClaims:
    if not token or "." not in token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or malformed session token",
        )
    try:
        payload_b64, sig_b64 = token.split(".", 1)
        secret = settings.session_secret.get_secret_value().encode("utf-8")
        expected_sig = hmac.new(secret, payload_b64.encode("ascii"), hashlib.sha256).digest()
        provided_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(expected_sig, provided_sig):
            raise ValueError("Invalid token signature")

        raw_payload = _b64url_decode(payload_b64)
        claims = SessionClaims.model_validate_json(raw_payload)
        if claims.exp < int(time.time()):
            raise ValueError("Session token expired")
        return claims
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token",
        )


def verify_ws_origin(origin: Optional[str], host: Optional[str], settings: Settings) -> bool:
    """Protect WebSocket endpoints against Cross-Site WebSocket Hijacking (CSWSH)."""
    if not origin:
        # Non-browser CLI/test clients may omit Origin; browser connections always send Origin.
        return settings.app_env == "development"

    normalized = origin.strip().rstrip("/")
    if normalized in settings.allowed_origins:
        return True

    # Allow exact same-host origin (e.g. Cloud Run *.run.app URL serving both SPA & WSS)
    if host:
        parsed = urlparse(normalized)
        if parsed.netloc and parsed.netloc.lower() == host.lower():
            return True

    return False


def get_current_session(
    authorization: Optional[str] = Header(default=None),
    settings: Settings = Depends(get_settings),
) -> SessionClaims:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authorization Bearer token required",
        )
    token = authorization.split(" ", 1)[1].strip()
    return verify_session_token(token, settings)


def require_branch_manager(
    claims: SessionClaims = Depends(get_current_session),
) -> SessionClaims:
    if claims.role != "branch_manager":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tier-3 financial approval requires branch_manager authority",
        )
    return claims
