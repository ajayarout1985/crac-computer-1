from types import SimpleNamespace

from httpx import ASGITransport, AsyncClient
import pytest

from app.cloudflare.d1_app import app


class FakeD1Statement:
    def __init__(self, result: object) -> None:
        self._result = result

    async def first(self):
        return self._result


class FakeD1Binding:
    def __init__(self, result: object) -> None:
        self.result = result
        self.queries: list[str] = []

    def prepare(self, query: str) -> FakeD1Statement:
        self.queries.append(query)
        return FakeD1Statement(self.result)


class WorkerEnvironment:
    def __init__(self, app, binding: FakeD1Binding) -> None:
        self.app = app
        self.binding = binding

    async def __call__(self, scope, receive, send) -> None:
        worker_scope = dict(scope)
        worker_scope["env"] = SimpleNamespace(crac_computer_db=self.binding)
        await self.app(worker_scope, receive, send)


@pytest.mark.anyio
async def test_worker_health_queries_d1_binding() -> None:
    binding = FakeD1Binding({"1": 1})
    worker = WorkerEnvironment(app, binding)
    async with AsyncClient(
        transport=ASGITransport(app=worker),
        base_url="http://worker.test",
    ) as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
    assert binding.queries == ["SELECT 1"]


@pytest.mark.anyio
async def test_worker_health_reports_empty_d1_result_as_unavailable() -> None:
    worker = WorkerEnvironment(app, FakeD1Binding(None))
    async with AsyncClient(
        transport=ASGITransport(app=worker),
        base_url="http://worker.test",
    ) as client:
        response = await client.get("/api/v1/health")

    assert response.status_code == 503
    assert response.json() == {"status": "error", "database": "unavailable"}


@pytest.mark.anyio
async def test_worker_version_endpoint_uses_api_version_contract() -> None:
    worker = WorkerEnvironment(app, FakeD1Binding(None))
    async with AsyncClient(
        transport=ASGITransport(app=worker),
        base_url="http://worker.test",
    ) as client:
        response = await client.get("/api/v1/version")

    assert response.status_code == 200
    assert response.json() == {
        "name": "CRAC COMPUTER API",
        "version": "0.1.0",
        "api_version": "v1",
    }
