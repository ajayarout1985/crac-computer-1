"""Validated application settings loaded from environment variables and .env."""

from pathlib import Path
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Application settings with safe development defaults."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_env: str = "development"
    log_level: str = "INFO"
    api_host: str = "127.0.0.1"
    api_port: int = Field(default=8000, gt=0, le=65535)
    database_url: str = "sqlite:///./crac_computer.db"
    secret_key: SecretStr = SecretStr("development-only-not-for-production")
    algorithm: str = "HS256"
    jwt_access_token_minutes: int = Field(default=15, gt=0)
    jwt_refresh_token_days: int = Field(default=7, gt=0)
    cors_origins: str = "http://localhost:4200,http://127.0.0.1:4200"
    frontend_base_url: str = "http://localhost:4200"
    storage_root: Path = Path("./static")
    public_asset_base_url: str = "http://localhost:8000/static"
    institute_name: str = "CRAC COMPUTER"
    institute_address: str = "Agarapada, Bhadrak – 756115, Odisha, India"
    institute_phone: str | None = None
    institute_email: str | None = None
    institute_website: str | None = None
    default_currency: str = "INR"

    @field_validator("algorithm")
    @classmethod
    def require_supported_jwt_algorithm(cls, value: str) -> str:
        if value != "HS256":
            raise ValueError("Only HS256 JWT signing is supported.")
        return value

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.app_env.lower() == "production":
            secret = self.secret_key.get_secret_value()
            scheme = urlsplit(self.database_url).scheme.split("+", maxsplit=1)[0]
            if len(secret) < 32 or secret == "development-only-not-for-production":
                raise ValueError("Production SECRET_KEY must contain at least 32 characters")
            if scheme != "postgresql":
                raise ValueError("Production DATABASE_URL must use PostgreSQL")
            if "*" in self.cors_origins:
                raise ValueError("Production CORS_ORIGINS must not contain a wildcard")
        return self


settings = Settings()

API_V1_PREFIX = "/api/v1"
STORAGE_ROOT_PATH = settings.storage_root
PUBLIC_ASSET_BASE_URL = settings.public_asset_base_url
DEFAULT_CURRENCY = settings.default_currency