"""Database-backed, privacy-preserving rate limits for public endpoints."""

import hashlib
import hmac
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from sqlalchemy import case, delete, select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.public import PublicRateLimit


def enforce_public_rate_limit(
    db: Session,
    purpose: str,
    client_ip: str,
    maximum_requests: int,
    window_seconds: int,
) -> None:
    now = datetime.now(UTC)
    cutoff = now - timedelta(seconds=window_seconds)
    key_material = f"{purpose}:{client_ip}".encode("utf-8")
    bucket_key = hmac.new(
        settings.secret_key.get_secret_value().encode("utf-8"),
        key_material,
        hashlib.sha256,
    ).hexdigest()

    db.execute(
        delete(PublicRateLimit).where(
            PublicRateLimit.window_started_at < now - timedelta(days=1)
        )
    )
    values = {
        "key": bucket_key,
        "window_started_at": now,
        "request_count": 1,
    }
    dialect = db.get_bind().dialect.name
    if dialect == "postgresql":
        statement = postgresql_insert(PublicRateLimit).values(**values)
    elif dialect == "sqlite":
        statement = sqlite_insert(PublicRateLimit).values(**values)
    else:
        raise RuntimeError(f"Unsupported rate-limit database dialect: {dialect}")

    statement = statement.on_conflict_do_update(
        index_elements=[PublicRateLimit.key],
        set_={
            "window_started_at": case(
                (PublicRateLimit.window_started_at <= cutoff, now),
                else_=PublicRateLimit.window_started_at,
            ),
            "request_count": case(
                (PublicRateLimit.window_started_at <= cutoff, 1),
                else_=PublicRateLimit.request_count + 1,
            ),
        },
    )
    db.execute(statement)
    request_count = db.scalar(
        select(PublicRateLimit.request_count).where(
            PublicRateLimit.key == bucket_key
        )
    )
    db.commit()
    if request_count is None:
        raise RuntimeError("The public rate-limit counter could not be read.")
    if request_count > maximum_requests:
        raise HTTPException(
            status_code=429,
            detail="Too many requests. Please try again later.",
            headers={"Retry-After": str(window_seconds)},
        )
