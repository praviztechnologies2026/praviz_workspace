from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core.config import settings
from app.core.database import check_db_health, close_async_client, get_db
from app.core.exceptions import register_exception_handlers
from app.core.indexes import ensure_indexes_async
from app.modules.auth.router import router as auth_router
from app.modules.notifications.router import router as notifications_router
from app.modules.projects.router import router as projects_router
from app.modules.reports.router import router as reports_router
from app.modules.tasks.router import router as tasks_router
from app.modules.tickets.router import router as tickets_router
from app.modules.users.router import router as users_router


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        settings.upload_path.mkdir(parents=True, exist_ok=True)
    except OSError:
        # Read-only serverless filesystems require UPLOAD_DIR=/tmp/...
        pass
    try:
        await ensure_indexes_async(get_db())
    except Exception:
        # Allow API startup even if MongoDB is momentarily warming up
        pass
    yield
    await close_async_client()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        description=f"{settings.APP_TAGLINE} — Task & Issue Management API (MongoDB)",
        version="1.0.0",
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        docs_url=f"{settings.API_V1_PREFIX}/docs",
        redoc_url=f"{settings.API_V1_PREFIX}/redoc",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
    )

    @app.middleware("http")
    async def add_security_headers(request: Request, call_next) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        if settings.is_production:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    register_exception_handlers(app)

    prefix = settings.API_V1_PREFIX
    app.include_router(auth_router, prefix=prefix)
    app.include_router(users_router, prefix=prefix)
    app.include_router(projects_router, prefix=prefix)
    app.include_router(tasks_router, prefix=prefix)
    app.include_router(tickets_router, prefix=prefix)
    app.include_router(notifications_router, prefix=prefix)
    app.include_router(reports_router, prefix=prefix)

    @app.get("/", tags=["Health"])
    def root() -> dict[str, str]:
        return {
            "status": "ok",
            "app": settings.APP_NAME,
            "tagline": settings.APP_TAGLINE,
            "health": "/health",
            "db_health": f"{prefix}/health/db",
            "docs": f"{prefix}/docs",
        }

    @app.get("/health", tags=["Health"])
    def health() -> dict[str, str]:
        return {
            "status": "ok",
            "app": settings.APP_NAME,
            "tagline": settings.APP_TAGLINE,
            "database": "mongodb",
            "environment": settings.APP_ENV,
        }

    @app.get(f"{prefix}/health/db", tags=["Health"])
    async def health_db() -> JSONResponse:
        ok = await check_db_health()
        if not ok:
            return JSONResponse(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                content={"status": "error", "database": "unreachable"},
            )
        return JSONResponse(content={"status": "ok", "database": "mongodb_connected"})

    return app


app = create_app()
