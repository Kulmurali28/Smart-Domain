from fastapi import Header, HTTPException, Depends
from typing import Annotated
import logging

from .jwk_loader import verify_token

logger = logging.getLogger("smartdomain.auth")


async def get_current_user(
    authorization: str = Header(None)
) -> dict:
    """
    Verifies Supabase JWT token.
    Supports both HS256 (symmetric) and ES256/RS256 (asymmetric JWKS).
    """
    if not authorization:
        logger.warning("Auth check failed: No Authorization header present")
        raise HTTPException(
            status_code=401,
            detail="Authorization header missing",
        )

    if not authorization.startswith("Bearer "):
        logger.warning("Auth check failed: Invalid authorization header format")
        raise HTTPException(
            status_code=401,
            detail="Invalid authorization format",
        )

    token = authorization[len("Bearer "):].strip()
    if not token:
        raise HTTPException(status_code=401, detail="Authorization token missing")

    try:
        payload = await verify_token(token)

        user_id = payload.get("sub")
        if not user_id:
            logger.warning("Auth check failed: Token valid but missing 'sub' claim")
            raise HTTPException(status_code=401, detail="Invalid token: missing subject")

        return {
            "user_id": user_id,
            "email": payload.get("email", ""),
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.warning(f"Auth check failed: {e}")
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired authentication token",
        )


# Shorthand type for use in route parameters
CurrentUser = Annotated[dict, Depends(get_current_user)]
