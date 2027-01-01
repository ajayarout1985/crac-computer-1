"""Minimal FastAPI surface used while D1-backed service routes are migrated."""

from typing import Protocol, cast

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse


class D1Statement(Protocol):
    async def first(self) -> object | None: ...


class D1Binding(Protocol):
    def prepare(self, query: str) -> D1Statement: ...

app = FastAPI(
    title="CRAC COMPUTER API",
    version="0.1.0",
    description="CRAC COMPUTER API running on Cloudflare Workers and D1",
    docs_url="/api/v1/docs",
    redoc_url="/api/v1/redoc",
    openapi_url="/api/v1/openapi.json",
)


def _d1_binding(request: Request) -> D1Binding:
    env = request.scope.get("env")
    if env is None:
        raise RuntimeError("Cloudflare Worker environment is unavailable.")
    binding = getattr(env, "crac_computer_db", None)
    if binding is None:
        raise RuntimeError("The crac_computer_db binding is unavailable.")
    return cast(D1Binding, binding)


@app.get("/api/v1/health", summary="Check API and D1 health")
async def health_check(request: Request) -> JSONResponse:
    connected = await _d1_binding(request).prepare("SELECT 1").first()
    healthy = connected is not None
    return JSONResponse(
        status_code=(
            status.HTTP_200_OK
            if healthy
            else status.HTTP_503_SERVICE_UNAVAILABLE
        ),
        content={
            "status": "ok" if healthy else "error",
            "database": "ok" if healthy else "unavailable",
        },
    )


@app.get("/api/v1/version", summary="Get API version information")
async def version(request: Request) -> dict[str, str]:
    return {
        "name": request.app.title,
        "version": request.app.version,
        "api_version": "v1",
    }
