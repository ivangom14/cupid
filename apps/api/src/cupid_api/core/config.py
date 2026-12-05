"""Application settings, loaded from environment variables and an optional `.env` file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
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

    @property
    def docs_enabled(self) -> bool:
        return self.app_env != "production"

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
