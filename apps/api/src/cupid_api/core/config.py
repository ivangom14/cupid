"""Application settings, loaded from environment variables and an optional `.env` file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url

from cupid_api import __version__

AppEnv = Literal["development", "test", "staging", "production"]

# apps/api/.env, independent of the current working directory.
_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"

DEFAULT_DATABASE_URL = "postgresql+psycopg://cupid:cupid_dev_password@localhost:5432/cupid"
DEFAULT_TEST_DATABASE_URL = (
    "postgresql+psycopg://cupid:cupid_dev_password@localhost:5432/cupid_test"
)
_SANDBOX_ENVS: frozenset[str] = frozenset({"development", "test"})
_WEAK_PASSWORDS = {"", "cupid_dev_password", "cupid", "postgres", "password", "changeme"}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=_ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "cupii"
    app_env: AppEnv = "development"
    api_version: str = __version__
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    # Secrets are SecretStr so they never leak through repr()/logs.
    database_url: SecretStr = SecretStr(DEFAULT_DATABASE_URL)
    test_database_url: SecretStr = SecretStr(DEFAULT_TEST_DATABASE_URL)

    cors_origins: list[str] = Field(
        default_factory=lambda: ["http://localhost:8081", "http://localhost:19006"]
    )

    db_pool_size: int = Field(default=5, ge=1)
    db_max_overflow: int = Field(default=10, ge=0)
    db_pool_timeout: float = Field(default=30.0, gt=0)
    db_pool_recycle: int = Field(default=1800, ge=-1)
    db_connect_timeout: int = Field(default=5, ge=1)
    db_ready_timeout: float = Field(default=2.0, gt=0)

    # Development sandbox (`/api/v1/me/*` with `X-Dev-User-Id`, in-memory). NOT authentication.
    # Off by default; see `_sandbox_guard` for the double explicit opt-in.
    dev_sandbox_enabled: bool = False

    @property
    def docs_enabled(self) -> bool:
        return self.app_env != "production"

    @field_validator("dev_sandbox_enabled", mode="before")
    @classmethod
    def _strict_sandbox_flag(cls, value: object) -> object:
        """Only an unambiguous true/false is accepted: typos never enable the sandbox."""
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in ("", "false"):
                return False
            if normalized == "true":
                return True
        msg = "dev_sandbox_enabled must be exactly 'true' or 'false'"
        raise ValueError(msg)

    @model_validator(mode="after")
    def _sandbox_guard(self) -> Self:
        """Double explicit opt-in: APP_ENV set explicitly to development/test AND the flag.

        `app_env` defaults to development for local convenience, so the default alone must never
        mount the sandbox (a deployment that forgets APP_ENV keeps it off).
        """
        if not self.dev_sandbox_enabled:
            return self
        if self.app_env not in _SANDBOX_ENVS:
            msg = "dev_sandbox_enabled is only allowed in development and test"
            raise ValueError(msg)
        if "app_env" not in self.model_fields_set:
            msg = "dev_sandbox_enabled requires APP_ENV to be set explicitly (development or test)"
            raise ValueError(msg)
        return self

    @model_validator(mode="after")
    def _production_guard(self) -> Self:
        if self.app_env == "production":
            password = make_url(self.database_url.get_secret_value()).password
            if password is None or password in _WEAK_PASSWORDS:
                msg = "production requires non-default database credentials"
                raise ValueError(msg)
            if "*" in self.cors_origins:
                msg = "production must not allow wildcard CORS origins"
                raise ValueError(msg)
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
