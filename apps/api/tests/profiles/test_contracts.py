import json
from pathlib import Path

import httpx

from cupid_api.contracts import CONTRACTS_DIR, build_contracts, main

ROOT_CONTRACTS = Path(__file__).resolve().parents[4] / "contracts"


def test_contracts_dir_is_repo_root_contracts() -> None:
    assert CONTRACTS_DIR == ROOT_CONTRACTS


def test_committed_contracts_are_fresh() -> None:
    for name, content in build_contracts().items():
        assert (ROOT_CONTRACTS / name).read_text(encoding="utf-8") == content, (
            f"{name} is stale: run `make contracts`"
        )


def test_check_command_succeeds() -> None:
    assert main(["check"]) == 0
    assert main(["bogus"]) == 2


async def test_catalog_endpoint_matches_catalog_file(client: httpx.AsyncClient) -> None:
    r = await client.get("/api/v1/catalog/profile")
    file_data = json.loads((ROOT_CONTRACTS / "profile-catalog.json").read_text(encoding="utf-8"))
    assert r.json() == file_data
