"""Alembic environment (async). URL: config.attributes["url"] or settings.DATABASE_URL."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import create_async_engine

from cupid_api.core.config import get_settings
from cupid_api.core.db import Base
from cupid_api.modules.chat.infrastructure import models as _chat_models  # noqa: F401
from cupid_api.modules.connections.infrastructure import models as _connections_models  # noqa: F401
from cupid_api.modules.evaluations.infrastructure import models as _evaluations_models  # noqa: F401
from cupid_api.modules.identity.infrastructure import models as _identity_models  # noqa: F401
from cupid_api.modules.matchmaking.infrastructure import models as _matchmaking_models  # noqa: F401
from cupid_api.modules.matchmaking.infrastructure import quip_models as _quip_models  # noqa: F401
from cupid_api.modules.moderation.infrastructure import models as _moderation_models  # noqa: F401
from cupid_api.modules.notifications.infrastructure import models as _notification_models  # noqa: F401
from cupid_api.modules.photos.infrastructure import models as _photo_models  # noqa: F401
from cupid_api.modules.profiles.infrastructure import models as _profiles_models  # noqa: F401
from cupid_api.modules.reputation.infrastructure import models as _reputation_models  # noqa: F401
from cupid_api.modules.safety.infrastructure import models as _safety_models  # noqa: F401

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = Base.metadata

# Tables owned by extensions (PostGIS' `spatial_ref_sys`) are not part of our metadata.
_EXTENSION_TABLES = {"spatial_ref_sys"}


def _include_object(object_: object, name: str | None, type_: str, *_: object) -> bool:
    return not (type_ == "table" and name in _EXTENSION_TABLES)


def _url() -> str:
    override = config.attributes.get("url")
    if override:
        return str(override)
    return get_settings().database_url.get_secret_value()


def run_migrations_offline() -> None:
    context.configure(
        url=_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def _do_run(connection: Connection) -> None:
    context.configure(
        connection=connection, target_metadata=target_metadata, include_object=_include_object
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    engine = create_async_engine(_url())
    async with engine.connect() as connection:
        await connection.run_sync(_do_run)
    await engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
