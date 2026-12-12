"""Devtools tests use the real PostgreSQL `cupid_test` (migrated and truncated per test)."""

from tests.identity.conftest import (  # noqa: F401  (fixtures are registered by import)
    clean_tables,
    migrated_database,
)
