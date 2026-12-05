import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api.routes_http import router as http_router
from app.api.routes_ws import router as ws_router
from app.config import get_settings
from app.db.cbs_store import CBSSandboxStore
from app.knowledge.policy_index import get_policy_index
from app.security.rate_limit import SlidingWindowRateLimiter

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("sahayak.app")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.store = CBSSandboxStore(settings.db_path)
    app.state.policy_index = get_policy_index()
    app.state.http_limiter = SlidingWindowRateLimiter(
        max_requests=settings.rate_limit_http_per_min,
        window_seconds=60.0,
    )
    app.state.ws_limiter = SlidingWindowRateLimiter(
        max_requests=settings.rate_limit_ws_frames_per_sec,
        window_seconds=1.0,
    )
    app.state.ws_active_counts = {}
    if settings.app_env == "production" and not settings.session_secret_explicit:
        logger.warning(
            "SESSION_SECRET was auto-generated; set a shared SESSION_SECRET env var for multi-instance Cloud Run scaling."
        )
    logger.info(
        "Sahayak Copilot ready | env=%s | ai_mode=%s | clauses=%d",
        settings.app_env,
        settings.resolved_ai_mode(),
        len(app.state.policy_index.clauses),
    )
    try:
        yield
    finally:
        app.state.store.close()


def create_app() -> FastAPI:
    settings = get_settings()
    is_prod = settings.app_env == "production"
    docs_url = None if is_prod else "/docs"
    redoc_url = None if is_prod else "/redoc"
    openapi_url = None if is_prod else "/openapi.json"

    app = FastAPI(
        title="Sahayak Copilot API",
        version="1.0.0",
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type"],
    )

    @app.middleware("http")
    async def security_and_rate_limit_middleware(request: Request, call_next):
        client_ip = request.client.host if request.client else "unknown"
        limiter: SlidingWindowRateLimiter | None = getattr(request.app.state, "http_limiter", None)
        if limiter and request.url.path.startswith("/api/") and not limiter.allow(client_ip):
            return JSONResponse(status_code=429, content={"detail": "Rate limit exceeded"})

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "microphone=(self), camera=(), geolocation=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "connect-src 'self' ws: wss:; "
            "frame-ancestors 'none';"
        )
        if settings.app_env == "production":
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    app.include_router(http_router)
    app.include_router(ws_router)

    # Serve compiled React frontend when deployed as single container (e.g. Cloud Run)
    dist_dir = (Path(__file__).resolve().parents[2] / "frontend" / "dist").resolve()

    if dist_dir.exists():
        assets_dir = dist_dir / "assets"
        worklets_dir = dist_dir / "worklets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")
        if worklets_dir.exists():
            app.mount("/worklets", StaticFiles(directory=worklets_dir), name="worklets")

        @app.get("/{full_path:path}")
        async def serve_spa(full_path: str):
            # Prevent path traversal outside dist_dir
            if full_path.startswith(("api/", "ws/", "healthz", "readyz")):
                raise HTTPException(status_code=404, detail="Not found")
            candidate = (dist_dir / full_path).resolve()
            if full_path and candidate.is_file() and candidate.is_relative_to(dist_dir):
                return FileResponse(candidate)
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
