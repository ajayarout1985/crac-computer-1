from typing import Annotated

from fastapi import Query
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import create_engine

from app.api.v1 import system
from app.core import dependencies
from app.main import create_app


@pytest.mark.anyio
async def test_health_and_version_endpoints(monkeypatch) -> None:
    test_engine = create_engine("sqlite://")
    monkeypatch.setattr(dependencies, "sync_engine", test_engine)
    async with AsyncClient(
        transport=ASGITransport(app=create_app()),
        base_url="http://test",
    ) as client:
        health_response = await client.get("/api/v1/health")
        version_response = await client.get("/api/v1/version")
        legacy_health_response = await client.get("/health")

    assert health_response.status_code == 200
    assert health_response.json() == {"status": "ok", "database": "ok"}
    assert legacy_health_response.status_code == 200
    assert legacy_health_response.json() == {
        "status": "ok",
        "message": "Database connection healthy",
    }
    assert version_response.status_code == 200
    assert version_response.json() == {
        "name": "CRAC COMPUTER API",
        "version": "0.1.0",
        "api_version": "v1",
    }
    test_engine.dispose()


@pytest.mark.anyio
async def test_health_reports_database_unavailable(monkeypatch) -> None:
    monkeypatch.setattr(system, "database_is_healthy", lambda: False)

    async with AsyncClient(
        transport=ASGITransport(app=create_app()),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}


@pytest.mark.anyio
async def test_http_errors_use_common_response_shape() -> None:
    async with AsyncClient(
        transport=ASGITransport(app=create_app()),
        base_url="http://test",
    ) as client:
        response = await client.get("/api/v1/missing")

    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "http_error",
            "message": "Not Found",
        }
    }


@pytest.mark.anyio
async def test_validation_errors_use_common_response_shape() -> None:
    app = create_app()

    @app.get("/test-validation")
    def validation_route(value: Annotated[int, Query(gt=0)]) -> int:
        return value

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/test-validation?value=0")

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert response.json()["error"]["details"][0]["location"] == [
        "query",
        "value",
    ]
