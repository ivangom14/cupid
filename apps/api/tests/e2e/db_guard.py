"""Guard (Phase 13, D-05): the suite TRUNCATEs and downgrades its database, so it must never point
at one that is not clearly a test database (e.g. the development database)."""

from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError


def database_guard_problem(url: str) -> str | None:
    """None if `url` names a test database; otherwise why the suite refuses (never the password)."""
    try:
        database = make_url(url).database or ""
    except (ArgumentError, ValueError):
        return "TEST_DATABASE_URL is not a valid database URL"
    if "test" not in database.lower():
        return (
            f"refusing to run: the TEST_DATABASE_URL database {database!r} does not contain 'test'. "
            "The suite wipes its database; point it at a dedicated one (e.g. cupid_test)."
        )
    return None
