"""Async SQLAlchemy engine/session plumbing."""

from collections.abc import AsyncIterator

from fastapi import Request
from sqlalchemy import MetaData, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from cupid_api.core.config import Settings

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _connect_args(settings: Settings) -> dict[str, object]:
    """Server-side limits for every pooled connection (A-02). 0 = leave the server default."""
    limits = {
        "statement_timeout": settings.db_statement_timeout_ms,
        "lock_timeout": settings.db_lock_timeout_ms,
        "idle_in_transaction_session_timeout": settings.db_idle_in_transaction_timeout_ms,
    }
    args: dict[str, object] = {"connect_timeout": settings.db_connect_timeout}
    options = " ".join(f"-c {name}={value}" for name, value in limits.items() if value)
    if options:
        args["options"] = options
    return args


async def set_local_timeouts(
    session: AsyncSession,
    *,
    statement_ms: int | None = None,
    lock_ms: int | None = None,
    idle_in_transaction_ms: int | None = None,
) -> None:
    """Override the connection limits for the CURRENT transaction only (`SET LOCAL`). For work
    that is legitimately long or intentionally idle (maintenance, advisory-lock guards)."""
    for name, value in (
        ("statement_timeout", statement_ms),
        ("lock_timeout", lock_ms),
        ("idle_in_transaction_session_timeout", idle_in_transaction_ms),
    ):
        if value is not None:
            await session.execute(
                text("SELECT set_config(:name, :value, true)"), {"name": name, "value": str(value)}
            )


def create_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(
        settings.database_url.get_secret_value(),
        pool_pre_ping=True,
        # Never echo statement parameters (user text) into exception messages or logs.
        hide_parameters=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        pool_recycle=settings.db_pool_recycle,
        connect_args=_connect_args(settings),
    )


def create_sessionmaker(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    sessionmaker: async_sessionmaker[AsyncSession] = request.app.state.sessionmaker
    async with sessionmaker() as session:
        yield session
