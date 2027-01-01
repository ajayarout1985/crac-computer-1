import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_production_settings_require_postgresql_and_strong_secret() -> None:
    production = Settings(
        app_env="production",
        database_url="postgresql://user:password@localhost/crac",
        secret_key="s" * 32,
    )
    assert production.app_env == "production"

    with pytest.raises(ValidationError, match="PostgreSQL"):
        Settings(
            app_env="production",
            database_url="sqlite:///./local.db",
            secret_key="s" * 32,
        )

    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(
            app_env="production",
            database_url="postgresql://user:password@localhost/crac",
            secret_key="short",
        )
