"""Jalora AI — FastAPI application factory."""
from __future__ import annotations

import logging
import os
import time
import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from app.api import api_router
from app.config import get_settings, validate_settings
from app.errors import (
    AuthError,
    JaloraError,
    api_error_handler,
    unhandled_error_handler,
)
from app.services import metrics as metrics_service

# Import provider extensions early — this monkey-patches build_provider_specs
# and AUTO_PRIORITY in model_router.py (restricted) to register LMStudio,
# Jan.ai, Cohere, Cerebras, and Perplexity as routing candidates. Must happen
# before any ModelRouter singleton is created.
from app.services import provider_extensions  # noqa: F401
from app.services.rate_limiter import (
    RateLimitBackendUnavailable,
    check_rate_limit,
    get_rate_limiter,
)
from app.services.tracing import init_tracing
from app.startup import startup_warnings
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

logging.basicConfig(
    level=os.environ.get("JALORA_LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("jalora")

# ---- static frontend: serve the React build from frontend-react/dist ------
REACT_DIST = Path(__file__).resolve().parents[2] / "frontend-react" / "dist"


def create_app() -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        from app.database.session import init_db
        from app.services import scheduler as scheduler_service
        from app.services.ollama_memory import get_monitor as get_ollama_monitor
        from app.tools import registry

        warnings = validate_settings(settings)
        if settings.auto_migrate or settings.env.lower() == "test":
            init_db()
        else:
            logger.info("Jalora startup migration skipped (JALORA_AUTO_MIGRATE=false)")

        init_tracing(settings)
        startup_warnings.clear()
        startup_warnings.extend(warnings)
        logger.info(
            "Jalora process ready | env=%s | tools=%d | warnings=%d",
            settings.env, len(registry.all()), len(warnings),
        )

        async def start_background_services() -> None:
            try:
                # APScheduler uses asyncio.run_in_executor and must be created
                # in the application's event loop, not in a worker thread.
                scheduler_service.start_scheduler()
                if settings.env.lower() != "test" and settings.ollama_enabled:
                    get_ollama_monitor().start()
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "Background startup service initialization failed: %s",
                    type(exc).__name__,
                )

        background_startup = asyncio.create_task(start_background_services())
        yield
        if not background_startup.done():
            background_startup.cancel()
        await get_ollama_monitor().stop()
        scheduler_service.stop_scheduler()

    app = FastAPI(
        title=settings.app_name,
        version=settings.version,
        description="Multimodal, memory-enabled, tool-using AI assistant.",
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_origin_regex=settings.cors_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.add_exception_handler(JaloraError, api_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)

    @app.exception_handler(StarletteHTTPException)
    async def api_http_error_handler(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        if request.url.path.startswith("/api/") and exc.status_code == 404:
            message = exc.detail if isinstance(exc.detail, str) else "Request failed"
            return JSONResponse(
                status_code=exc.status_code,
                headers=exc.headers,
                content={
                    "success": False,
                    "message": message,
                    "error": {"code": "NOT_FOUND", "details": message},
                },
            )
        return JSONResponse(
            status_code=exc.status_code,
            headers=exc.headers,
            content={"detail": exc.detail},
        )

    app.include_router(api_router)

    # ---- global rate-limit middleware (Phase L, sec 74) ---------------------
    # Applies a per-IP budget to all /api/ routes.  Uses Redis when
    # JALORA_REDIS_URL is set (multi-worker safe); falls back to in-memory.
    _rate_limiter = get_rate_limiter(settings.redis_url)

    @app.middleware("http")
    async def _global_rate_limit_middleware(request: Request, call_next):
        # Read-only list/read endpoints the UI polls on load are cheap (DB list
        # queries) and must never be starved by the shared per-IP budget — this
        # is the root cause of the "sometimes blank" sidebar / schedules /
        # workspace symptoms (a 429 was rendered as an empty state on a shared
        # IP). Only GET reads are whitelisted; writes stay rate-limited.
        _READ_LIST_PREFIXES = (
            "/api/conversations", "/api/schedules", "/api/tasks",
            "/api/workspace", "/api/memory",
            "/api/notifications/unread-count", "/api/approvals",
            "/api/devices/actions", "/api/devices/remote-commands/target",
            "/api/health",
        )
        if (request.method == "GET"
                and request.url.path.startswith(_READ_LIST_PREFIXES)):
            return await call_next(request)
        if settings.rate_limit_global_per_min > 0 and request.url.path.startswith("/api/"):
            client_ip = request.client.host if request.client else "unknown"
            # Also factor in authenticated user ID if available.
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                try:
                    from app.auth.security import decode_access_token

                    payload = decode_access_token(auth_header.removeprefix("Bearer ").strip())
                    client_ip = f"{client_ip}:{payload.get('sub', '')}"
                except AuthError:
                    logger.debug(
                        "Invalid bearer token on rate-limited request; using IP identity."
                    )
            key = f"global:{client_ip}"
            try:
                allowed = check_rate_limit(
                    _rate_limiter, key, settings.rate_limit_global_per_min
                )
            except RateLimitBackendUnavailable:
                logger.error("Request rejected because the shared rate-limit backend is unavailable.")
                return JSONResponse(
                    status_code=503,
                    content={
                        "success": False,
                        "message": "Request protection is temporarily unavailable.",
                        "error": {"code": "RATE_LIMITER_UNAVAILABLE"},
                    },
                )
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": "60"},
                    content={
                        "success": False,
                        "message": "Too many requests.",
                        "error": {"code": "RATE_LIMITED", "details": "Global rate limit exceeded."},
                    },
                )
        return await call_next(request)

    # ---- metrics middleware (Phase L, sec 58) -------------------------------
    # Records per-request latency and status code in the in-memory metrics store.
    @app.middleware("http")
    async def _metrics_middleware(request: Request, call_next):
        start = time.perf_counter()
        response: Response = await call_next(request)
        latency_ms = (time.perf_counter() - start) * 1000.0
        route = request.scope.get("route")
        metric_path = getattr(route, "path", None)
        if not isinstance(metric_path, str) or metric_path == "/{path:path}":
            metric_path = "/__unmatched__"
        metrics_service.record_request(
            metric_path, response.status_code, latency_ms
        )
        return response

    @app.middleware("http")
    async def _device_api_diagnostics(request: Request, call_next):
        path = request.url.path
        is_device_diagnostic = (
            path == "/api/health"
            or path.startswith("/api/devices/pair-requests")
        )
        response: Response = await call_next(request)
        if is_device_diagnostic:
            level = logging.WARNING if response.status_code >= 400 else logging.INFO
            logger.log(
                level,
                "API request method=%s path=%s status=%d",
                request.method,
                path,
                response.status_code,
            )
        return response

    # ---- static frontend: serve from the React build (frontend-react/dist) --
    root = REACT_DIST
    digest_for_cache_bust = {"Cache-Control": "no-cache, no-store, must-revalidate"}

    @app.get("/", include_in_schema=False)
    def index():
        index_file = root / "index.html"
        if index_file.is_file():
            return FileResponse(
                index_file,
                headers=digest_for_cache_bust,
            )
        return JSONResponse(
            {
                "service": settings.app_name,
                "status": "running",
                "health": "/api/health",
                "api_docs": "/api/docs",
            }
        )

    if root.is_dir() and (root / "index.html").is_file():
        assets = root / "assets"
        if assets.exists():
            app.mount("/assets", StaticFiles(directory=str(assets)), name="assets")

        # The SPA shell must never be cached: assets/ files are content-hashed
        # (immutable), but index.html must be revalidated so users always get the
        # latest bundle after a rebuild (Phase J stale-build bug).
        @app.get("/{path:path}", include_in_schema=False)
        def spa_fallback(path: str):
            # Never hijack API routes; serve static files if they exist.
            candidate = root / path
            if path and candidate.is_file():
                return FileResponse(candidate)
            api_prefixes = ("api", "docs", "openapi.json", "redoc")
            if path.startswith(api_prefixes):
                return JSONResponse(
                    status_code=404,
                    content={
                        "success": False,
                        "message": "Not found",
                        "error": {"code": "NOT_FOUND", "details": path},
                    },
                )
            return FileResponse(
                root / "index.html",
                headers=digest_for_cache_bust,
            )

    return app


app = create_app()
