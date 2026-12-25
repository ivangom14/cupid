import pytest

from tests.e2e.db_guard import database_guard_problem


@pytest.mark.parametrize("name", ["cupid_test", "cupid_test_d", "CUPID_TEST"])
def test_accepts_test_databases(name: str) -> None:
    assert database_guard_problem(f"postgresql+psycopg://u:p@localhost:5432/{name}") is None


@pytest.mark.parametrize("name", ["cupid", "cupid_e2e5", "production", ""])
def test_refuses_other_databases_without_leaking_the_password(name: str) -> None:
    problem = database_guard_problem(f"postgresql+psycopg://u:s3cret@localhost/{name}")
    assert problem is not None
    assert "s3cret" not in problem


def test_refuses_an_unparseable_url() -> None:
    assert database_guard_problem("not a url") is not None
