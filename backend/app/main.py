"""CRAC COMPUTER — FastAPI application factory."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import router as v1_router
from app.api.v1.system import health_check
from app.core.config import settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.dependencies import database_is_healthy


def create_app() -> FastAPI:
    configure_logging(settings.log_level)
    app = FastAPI(
        title="CRAC COMPUTER API",
        version="0.1.0",
        description="Institute Management API for CRAC COMPUTER",
        docs_url="/api/v1/docs",
        redoc_url="/api/v1/redoc",
        openapi_url="/api/v1/openapi.json",
    )
    register_error_handlers(app)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            origin.strip()
            for origin in settings.cors_origins.split(",")
            if origin.strip()
        ],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
    )
    app.include_router(v1_router, prefix="/api")

    @app.get("/", include_in_schema=False)
    async def root() -> dict[str, str]:
        return {"message": "CRAC COMPUTER API", "version": "0.1.0"}

    @app.get("/health", include_in_schema=False)
    def legacy_health() -> JSONResponse:
        healthy = database_is_healthy()
        return JSONResponse(
            status_code=200 if healthy else 503,
            content={
                "status": "ok" if healthy else "error",
                "message": (
                    "Database connection healthy"
                    if healthy
                    else "Database connection unavailable"
                ),
            },
        )

    return app


app = create_app()