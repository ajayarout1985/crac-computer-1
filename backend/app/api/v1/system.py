"""Versioned service health and version endpoints."""

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse

from app.core.dependencies import database_is_healthy

router = APIRouter(tags=["system"])


@router.get("/health", summary="Check API and database health")
def health_check() -> JSONResponse:
    healthy = database_is_healthy()
    return JSONResponse(
        status_code=status.HTTP_200_OK if healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
        content={
            "status": "ok" if healthy else "error",
            "database": "ok" if healthy else "unavailable",
        },
    )


@router.get("/version", summary="Get API version information")
def version(request: Request) -> dict[str, str]:
    return {
        "name": request.app.title,
        "version": request.app.version,
        "api_version": "v1",
    }
