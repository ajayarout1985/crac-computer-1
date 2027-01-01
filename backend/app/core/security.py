"""Password hashing, access JWTs, and refresh/CSRF token helpers."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from argon2 import PasswordHasher, Type
from argon2.exceptions import VerificationError

from app.core.config import settings
from app.models.user import User

JWT_ISSUER = "crac-computer-api"
PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=2,
    hash_len=32,
    salt_len=16,
    type=Type.ID,
)
_DUMMY_PASSWORD_HASH = PASSWORD_HASHER.hash("nonexistent-account-password")


def hash_password(password: str) -> str:
    return PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return PASSWORD_HASHER.verify(password_hash, password)
    except VerificationError:
        return False


def verify_password_or_dummy(password: str, password_hash: str | None) -> bool:
    return verify_password(password, password_hash or _DUMMY_PASSWORD_HASH)


def create_access_token(user: User, session_id: UUID) -> str:
    now = datetime.now(UTC)
    claims = {
        "sub": str(user.id),
        "sid": str(session_id),
        "jti": secrets.token_urlsafe(16),
        "token_type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_token_minutes),
        "iss": JWT_ISSUER,
    }
    return jwt.encode(
        claims,
        settings.secret_key.get_secret_value(),
        algorithm=settings.algorithm,
    )


def decode_access_token(token: str) -> dict[str, object]:
    claims: dict[str, object] = jwt.decode(
        token,
        settings.secret_key.get_secret_value(),
        algorithms=[settings.algorithm],
        issuer=JWT_ISSUER,
        options={
            "require": ["exp", "iat", "sub", "sid", "jti", "token_type", "iss"]
        },
    )
    if claims.get("token_type") != "access":
        raise jwt.InvalidTokenError("Unexpected token type")
    return claims


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_csrf_token(session_id: UUID) -> str:
    nonce = secrets.token_urlsafe(24)
    message = f"{session_id}:{nonce}".encode("utf-8")
    signature = hmac.new(
        settings.secret_key.get_secret_value().encode("utf-8"),
        message,
        hashlib.sha256,
    ).hexdigest()
    return f"{nonce}.{signature}"


def verify_csrf_token(token: str, session_id: UUID) -> bool:
    try:
        nonce, provided_signature = token.rsplit(".", maxsplit=1)
    except ValueError:
        return False
    message = f"{session_id}:{nonce}".encode("utf-8")
    expected_signature = hmac.new(
        settings.secret_key.get_secret_value().encode("utf-8"),
        message,
        hashlib.sha256,
    ).hexdigest()
    return hmac.compare_digest(provided_signature, expected_signature)
