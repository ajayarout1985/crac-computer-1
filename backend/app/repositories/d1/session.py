"""Small async adapter for Cloudflare's prepared-statement D1 binding."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol
from uuid import UUID


class D1Statement(Protocol):
    """Prepared statement surface provided by Cloudflare D1."""

    def bind(self, *values: object) -> D1Statement: ...

    async def first(self) -> Any: ...

    async def all(self) -> Any: ...

    async def run(self) -> Any: ...


class D1Binding(Protocol):
    """D1 binding surface used by the repositories."""

    def prepare(self, query: str) -> D1Statement: ...

    async def batch(self, statements: list[D1Statement]) -> Any: ...


class D1Database:
    """Provides parameterized D1 queries and atomic D1 batch writes."""

    def __init__(self, binding: D1Binding) -> None:
        self._binding = binding

    def prepare(
        self, query: str, parameters: Sequence[object] = ()
    ) -> D1Statement:
        statement = self._binding.prepare(query)
        return statement.bind(*parameters) if parameters else statement

    async def first(
        self, query: str, parameters: Sequence[object] = ()
    ) -> Any:
        return await self.prepare(query, parameters).first()

    async def all(
        self, query: str, parameters: Sequence[object] = ()
    ) -> list[Any]:
        result = await self.prepare(query, parameters).all()
        return list(result.results)

    async def run(
        self, query: str, parameters: Sequence[object] = ()
    ) -> Any:
        return await self.prepare(query, parameters).run()

    async def batch(self, statements: Sequence[D1Statement]) -> Any:
        if not statements:
            raise ValueError("A D1 batch must contain at least one statement.")
        return await self._binding.batch(list(statements))


def database_id(value: object) -> str:
    """Normalize UUID model values to the 32-character representation in SQLite."""
    if isinstance(value, UUID):
        return value.hex
    if isinstance(value, str):
        try:
            return UUID(value).hex
        except ValueError:
            return value
    return str(value)
