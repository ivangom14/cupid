"""Quip tests: the matchmaking test bed (real PostgreSQL). No network: `FakeGenerator` only."""

from tests.identity.conftest import (  # noqa: F401  (fixtures are registered by import)
    clean_tables,
    make_harness,
    migrated_database,
)
from tests.matchmaking.conftest import bed, make_bed  # noqa: F401
