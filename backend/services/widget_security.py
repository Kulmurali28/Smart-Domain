from datetime import datetime, timedelta, timezone
import ipaddress
import logging
from urllib.parse import urlparse

from fastapi import Header, HTTPException, Request
from jose import jwt, JWTError
from config import settings


def normalize_origin(origin: str | None) -> str:
    """Normalize an HTTP origin to lowercase scheme://netloc (no trailing slash)."""
    if not origin:
        return ""
    raw = origin.strip().rstrip("/")
    parsed = urlparse(raw)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme.lower()}://{parsed.netloc.lower()}"
    return raw.lower()


def _is_dev_local_origin(origin: str) -> bool:
    parsed = urlparse(origin)
    host = (parsed.hostname or "").lower()
    if not host:
        return False
    if host in ("localhost", "127.0.0.1", "::1"):
        return True
    try:
        ip_obj = ipaddress.ip_address(host)
        return ip_obj.is_loopback or ip_obj.is_private
    except ValueError:
        return False


# ── LAYER 1: Domain Validation ──────────────────────────

def validate_origin(
    origin: str | None,
    allowed_origins: list[str]
) -> bool:
    """
    Returns True if origin is allowed.
    - If '*' is in allowed_origins, all origins are accepted.
    - In development (ENVIRONMENT=development), localhost/private-IP origins are allowed.
    - In production, allowed_origins must be non-empty and match the normalized origin.
    """
    if settings.ENVIRONMENT == "development":
        if origin and _is_dev_local_origin(origin):
            return True
        if not allowed_origins:
            return True

    if not allowed_origins:
        return False

    if "*" in allowed_origins:
        return True

    if not origin:
        return False

    normalized_origin = normalize_origin(origin)
    normalized_allowed = {normalize_origin(o) for o in allowed_origins if o and o.strip()}
    return normalized_origin in normalized_allowed


# ── LAYER 2: Widget Session JWT ──────────────────────────

def create_widget_token(
    bot_id: str,
    domain: str
) -> str:
    """Creates short-lived JWT for widget sessions."""
    now = datetime.now(timezone.utc)
    duration = max(1, settings.WIDGET_TOKEN_EXPIRE_MINUTES)

    payload = {
        "bot_id": bot_id,
        "domain": normalize_origin(domain),
        "type": "widget_session",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=duration)).timestamp()),
    }

    return jwt.encode(
        payload,
        settings.WIDGET_JWT_SECRET,
        algorithm="HS256",
    )


def verify_widget_token(
    token: str,
    bot_id: str,
    origin: str | None = None,
) -> dict:
    """Verifies widget JWT, checks bot_id matches, and checks origin binding in production."""
    log = logging.getLogger("smartdomain.auth")

    try:
        payload = jwt.decode(
            token,
            settings.WIDGET_JWT_SECRET,
            algorithms=["HS256"],
            options={"leeway": 10},
        )
    except JWTError as e:
        log.warning(f"Widget session token invalid/expired: {e}")
        raise HTTPException(
            status_code=401,
            detail="Widget session expired or invalid",
        )

    if payload.get("type") != "widget_session":
        log.warning(f"Token type mismatch: {payload.get('type')}")
        raise HTTPException(status_code=401, detail="Invalid token type")

    if str(payload.get("bot_id", "")).lower() != str(bot_id).lower():
        log.warning(f"Token bot_id mismatch: {payload.get('bot_id')} vs {bot_id}")
        raise HTTPException(status_code=401, detail="Token bot_id mismatch")

    if settings.ENVIRONMENT != "development":
        token_domain = normalize_origin(payload.get("domain"))
        req_origin = normalize_origin(origin)
        if token_domain and req_origin and token_domain != req_origin:
            log.warning(f"Token origin mismatch: {token_domain} vs {req_origin}")
            raise HTTPException(status_code=403, detail="Origin mismatch for widget session")

    return payload


# ── LAYER 4: Token Refresh Detection ────────────────────

def should_refresh_token(payload: dict) -> bool:
    """Returns True if token expires in less than 10 minutes."""
    exp_ts = payload.get("exp", 0)
    exp = datetime.fromtimestamp(exp_ts, tz=timezone.utc)
    remaining = (exp - datetime.now(timezone.utc)).total_seconds()
    return remaining < 600


# ── COMBINED DEPENDENCY ──────────────────────────────────

async def verify_widget_request(
    request: Request,
    x_bot_id: str = Header(None),
    authorization: str = Header(None),
) -> dict:
    """
    FastAPI dependency for /api/chat endpoint.
    Validates bot existence, active flag, origin whitelist, and widget JWT.
    """
    import database

    if not x_bot_id:
        raise HTTPException(status_code=400, detail="X-Bot-Id header required")

    tenant = await database.get_tenant_by_bot_id(x_bot_id)
    if not tenant:
        raise HTTPException(status_code=404, detail="Bot not found")

    if not tenant.get("is_active", True):
        raise HTTPException(status_code=403, detail="This bot is currently disabled")

    origin = request.headers.get("origin")
    allowed = tenant.get("allowed_origins", [])
    if not validate_origin(origin, allowed):
        raise HTTPException(
            status_code=403,
            detail="This domain is not authorized to use this bot. Add your domain in the bot settings.",
        )

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Widget session token required. Initialize the widget first.",
        )

    token = authorization[len("Bearer "):].strip()
    payload = verify_widget_token(token, x_bot_id, origin=origin)

    return {"tenant": tenant, "jwt_payload": payload}
