from fastapi import APIRouter, Request, HTTPException
from pydantic import BaseModel
import logging

import database
from middleware.rate_limit import limiter
from services.widget_security import validate_origin, create_widget_token, normalize_origin

router = APIRouter(prefix="/api/widget", tags=["widget"])


class WidgetInitRequest(BaseModel):
    bot_id: str


@router.post("/init")
@limiter.limit("30/minute")
async def widget_init(
    body: WidgetInitRequest,
    request: Request,
):
    """
    Public endpoint — called by widget on page load.
    Validates domain, checks active state, returns config + session token.
    Rate limited to prevent abuse.
    """
    log = logging.getLogger("smartdomain.widget")
    origin = request.headers.get("origin", "")
    log.info(f"Widget init request for bot_id: {body.bot_id} from origin: {origin}")

    tenant = await database.get_tenant_by_bot_id(body.bot_id)
    if not tenant:
        log.warning(f"Widget init failed: Bot ID '{body.bot_id}' not found in database.")
        raise HTTPException(status_code=404, detail="Bot not found")

    if not tenant.get("is_active", True):
        raise HTTPException(status_code=403, detail="This bot is currently disabled")

    allowed = tenant.get("allowed_origins", [])
    if not validate_origin(origin, allowed):
        raise HTTPException(status_code=403, detail="Domain not authorized")

    domain = normalize_origin(origin) or "localhost"
    token = create_widget_token(body.bot_id, domain)

    return {
        "token": token,
        "bot_name": tenant.get("bot_name"),
        "welcome_message": tenant.get("welcome_message"),
        "fallback_message": tenant.get("fallback_message"),
        "primary_color": tenant.get("primary_color"),
        "suggested_questions": tenant.get("suggested_questions", []),
        "powered_by": "SmartDomain",
    }
