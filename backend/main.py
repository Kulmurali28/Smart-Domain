"""
SmartDomain — FastAPI Application Entrypoint

Multi-tenant RAG chatbot platform.
Stage 2: authentication enabled, route-scoped CORS, Supabase + Pinecone.
"""

import asyncio
import sys
import os
import logging
from contextlib import asynccontextmanager

# MANDATORY: Windows Proactor Loop for Playwright/Subprocesses
if sys.platform == "win32":
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    except Exception:
        pass

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

import database
from config import settings
from middleware.rate_limit import limiter
from services.llm_provider import get_available_models
from services.widget_security import normalize_origin

# Import routers
from routers.tenants import router as tenants_router
from routers.sources import router as sources_router
from routers.chat import router as chat_router
from routers.widget import router as widget_router
from routers.analytics import router as analytics_router
from routers.settings import router as settings_router
from routers.graph import router as graph_router

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
)
logger = logging.getLogger("smartdomain")


def _validate_production_config() -> None:
    """Fail fast on insecure or incomplete production configuration."""
    if settings.ENVIRONMENT != "production":
        return

    missing: list[str] = []
    if not settings.SUPABASE_URL:
        missing.append("SUPABASE_URL")
    if not settings.SUPABASE_SERVICE_KEY:
        missing.append("SUPABASE_SERVICE_KEY")
    if not settings.PINECONE_API_KEY:
        missing.append("PINECONE_API_KEY")
    if not settings.WIDGET_JWT_SECRET or settings.WIDGET_JWT_SECRET == "change-this-in-production" or len(settings.WIDGET_JWT_SECRET) < 32:
        missing.append("WIDGET_JWT_SECRET (must be a strong secret >= 32 chars)")
    if not settings.API_KEY_ENCRYPTION_KEY or len(settings.API_KEY_ENCRYPTION_KEY) < 16:
        missing.append("API_KEY_ENCRYPTION_KEY (must be >= 16 chars)")
    if not settings.FRONTEND_URL:
        missing.append("FRONTEND_URL")

    if missing:
        raise RuntimeError(
            "Refusing to start in production mode due to missing/insecure settings: "
            + ", ".join(missing)
        )


def _allowed_admin_origins() -> set[str]:
    origins: set[str] = set()
    if settings.FRONTEND_URL:
        for part in settings.FRONTEND_URL.split(","):
            norm = normalize_origin(part)
            if norm:
                origins.add(norm)
    if settings.ENVIRONMENT == "development":
        origins.update({
            "http://localhost:3000",
            "http://127.0.0.1:3000",
        })
    return origins


def _is_allowed_admin_origin(norm_origin: str) -> bool:
    if not norm_origin:
        return False
    if norm_origin in _allowed_admin_origins():
        return True
    # Allow Vercel git-branch/preview URLs for this project (e.g. smart-domain-git-main-*.vercel.app)
    if norm_origin.startswith("https://smart-domain-") and norm_origin.endswith(".vercel.app"):
        return True
    return False


def _is_widget_route(path: str) -> bool:
    return path.startswith("/api/widget/") or path.startswith("/api/chat")


# ---------------------------------------------------------------------------
# Lifespan (startup / shutdown)
# ---------------------------------------------------------------------------
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown tasks."""

    # ── STARTUP ──────────────────────────────────────────────
    _validate_production_config()

    logger.info(
        f"Config State: Env={settings.ENVIRONMENT}, "
        f"Supabase URL={'Set' if settings.SUPABASE_URL else 'Missing'}, "
        f"Pinecone={'Set' if settings.PINECONE_API_KEY else 'Missing'}, "
        f"Anthropic={'Set' if settings.ANTHROPIC_API_KEY else 'Missing'}, "
        f"Gemini={'Set' if settings.GEMINI_API_KEY else 'Missing'}, "
        f"OpenRouter={'Set' if settings.OPENROUTER_API_KEY else 'Missing'}, "
        f"Voyage={'Set' if settings.VOYAGE_API_KEY else 'Missing'}"
    )

    # Ensure persistent directories exist
    db_dir = os.path.dirname(settings.SQLITE_DB_PATH) or "./data"
    os.makedirs(db_dir, exist_ok=True)
    os.makedirs(settings.UPLOADS_DIR, exist_ok=True)

    # Initialise Database connection (Supabase)
    await database.init_db()
    logger.info("Supabase database connection verified")

    if not settings.VOYAGE_API_KEY and not settings.OPENAI_API_KEY:
        logger.warning("WARNING: No global embedding provider configured! Set VOYAGE_API_KEY or OPENAI_API_KEY.")
    else:
        provider = "Voyage AI" if settings.VOYAGE_API_KEY else "OpenAI"
        logger.info(f"Global Embedding provider: {provider}")

    has_llm = any([settings.ANTHROPIC_API_KEY, settings.GEMINI_API_KEY, settings.OPENROUTER_API_KEY])
    if not has_llm:
        logger.warning("WARNING: No global LLM provider configured! Set GEMINI_API_KEY, ANTHROPIC_API_KEY, or OPENROUTER_API_KEY.")
    else:
        from services.llm_provider import validate_provider, LLMProvider
        try:
            if settings.GEMINI_API_KEY:
                default_prov = LLMProvider.GEMINI
            elif settings.ANTHROPIC_API_KEY:
                default_prov = LLMProvider.CLAUDE
            else:
                default_prov = LLMProvider.OPENROUTER
            await validate_provider(default_prov, "system")
            logger.info(f"Default LLM Provider ({default_prov}) verified.")
        except Exception as e:
            logger.error(f"WARNING: Default LLM validation failed: {e}")

    logger.info("SmartDomain started successfully ✔")

    yield

    # ── SHUTDOWN ─────────────────────────────────────────────
    logger.info("SmartDomain shutting down …")


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="SmartDomain",
    version="1.1.0",
    description="Multi-tenant RAG chatbot platform (Supabase + Cloud AI APIs)",
    lifespan=lifespan,
)

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# ---------------------------------------------------------------------------
# Middlewares (Last added = outermost)
# ---------------------------------------------------------------------------

@app.middleware("http")
async def debug_log_middleware(request: Request, call_next):
    if settings.ENVIRONMENT == "development":
        import time
        start_time = time.time()
        try:
            response = await call_next(request)
            process_time = (time.time() - start_time) * 1000
            logger.info(f"REQ: {request.method} {request.url.path} - RESP: {response.status_code} ({process_time:.2f}ms)")
            return response
        except Exception as e:
            logger.error(f"Middleware Error: {e}")
            raise
    return await call_next(request)


@app.middleware("http")
async def scoped_cors_middleware(request: Request, call_next):
    """
    Route-scoped CORS:
    - Widget endpoints (/api/widget/*, /api/chat) accept cross-origin browser calls
      and rely on per-bot allowed_origins + widget JWT validation.
    - Admin/Graph/System endpoints only allow configured FRONTEND_URL origin(s).
    """
    origin = request.headers.get("origin")
    norm_origin = normalize_origin(origin)
    path = request.url.path
    is_widget = _is_widget_route(path)

    allow_origin_header: str | None = None
    if origin:
        if is_widget:
            allow_origin_header = origin
        else:
            if _is_allowed_admin_origin(norm_origin):
                allow_origin_header = origin

    if request.method == "OPTIONS":
        if origin and not allow_origin_header:
            return JSONResponse(status_code=403, content={"detail": "CORS origin not allowed"})
        preflight = Response(status_code=204)
        if allow_origin_header:
            preflight.headers["Access-Control-Allow-Origin"] = allow_origin_header
            preflight.headers["Vary"] = "Origin"
        preflight.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS, PATCH"
        preflight.headers["Access-Control-Allow-Headers"] = "Content-Type, Authorization, X-Requested-With, Accept, X-Bot-Id"
        preflight.headers["Access-Control-Max-Age"] = "600"
        return preflight

    response = await call_next(request)
    if allow_origin_header:
        response.headers["Access-Control-Allow-Origin"] = allow_origin_header
        response.headers["Vary"] = "Origin"
    return response


# ---------------------------------------------------------------------------
# Register routers
# ---------------------------------------------------------------------------
app.include_router(tenants_router)
app.include_router(sources_router)
app.include_router(chat_router)
app.include_router(widget_router)
app.include_router(analytics_router)
app.include_router(settings_router)
app.include_router(graph_router)


# ---------------------------------------------------------------------------
# System Endpoints
# ---------------------------------------------------------------------------
@app.get("/", tags=["system"])
async def root():
    """Root redirect / welcome message to prevent 404 logs."""
    return {"status": "ok", "message": "SmartDomain Backend API is running"}


@app.get("/favicon.ico", include_in_schema=False)
async def favicon():
    """Prevent 404 logs for browser favicon requests."""
    return {}


@app.get("/health", tags=["system"])
async def health_check():
    """Lightweight liveness probe."""
    return {"status": "ok", "version": "1.1.0", "db": "supabase"}


@app.get("/api/models", tags=["system"])
@app.get("/api/settings/models", tags=["system"])
async def get_models():
    """Returns available LLM provider models."""
    return get_available_models()
