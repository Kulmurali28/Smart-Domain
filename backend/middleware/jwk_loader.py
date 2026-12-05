import time
import httpx
import logging
from jose import jwt
from jose.exceptions import JWTError
from config import settings

logger = logging.getLogger("smartdomain.jwk")

_jwks_cache: dict | None = None
_jwks_fetched_at: float = 0.0
_JWKS_TTL_SECONDS = 3600


async def get_jwks(force_refresh: bool = False):
    """Fetches and caches the JWKS from Supabase project with a 1-hour TTL."""
    global _jwks_cache, _jwks_fetched_at
    now = time.monotonic()
    if not force_refresh and _jwks_cache and (now - _jwks_fetched_at) < _JWKS_TTL_SECONDS:
        return _jwks_cache

    try:
        url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/.well-known/jwks.json"
        async with httpx.AsyncClient(timeout=10.0) as client:
            res = await client.get(url)
            res.raise_for_status()
            _jwks_cache = res.json()
            _jwks_fetched_at = now
            return _jwks_cache
    except Exception as e:
        logger.error(f"Failed to fetch JWKS from Supabase: {e}")
        return _jwks_cache


def _expected_issuer() -> str | None:
    if settings.SUPABASE_URL:
        return f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1"
    return None


async def verify_token(token: str) -> dict:
    """
    Robust JWT verification.
    1. If HS256, uses SUPABASE_JWT_SECRET.
    2. If ES256/RS256, uses project JWKS (refreshing cache on unknown kid).
    """
    alg = "HS256"
    try:
        header = jwt.get_unverified_header(token)
        alg = header.get("alg", "HS256")
        kid = header.get("kid")

        issuer = _expected_issuer()
        decode_options = {"verify_aud": True}
        decode_kwargs = {
            "audience": "authenticated",
            "options": decode_options,
        }
        if issuer:
            decode_kwargs["issuer"] = issuer

        if alg == "HS256":
            if not settings.SUPABASE_JWT_SECRET:
                raise JWTError("SUPABASE_JWT_SECRET is not configured for HS256 verification")
            return jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                **decode_kwargs,
            )

        if alg not in ("ES256", "RS256"):
            raise JWTError(f"Unsupported JWT algorithm: {alg}")

        jwks = await get_jwks()
        if jwks and kid:
            known_kids = {k.get("kid") for k in jwks.get("keys", [])}
            if kid not in known_kids:
                jwks = await get_jwks(force_refresh=True)

        if not jwks:
            raise JWTError("JWKS not available")

        return jwt.decode(
            token,
            jwks,
            algorithms=[alg],
            **decode_kwargs,
        )
    except JWTError as e:
        logger.warning(f"JWT verification failed ({alg}): {e}")
        raise
