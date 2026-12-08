"""Export/check the generated contracts: `python -m cupid_api.contracts export|check`.

Writes `contracts/openapi.json` and `contracts/profile-catalog.json` at the repository root,
built from the app in development-sandbox mode. The mobile app generates its types from them.
"""

import json
import sys
from pathlib import Path
from typing import Any

from cupid_api.core.config import Settings
from cupid_api.main import create_app
from cupid_api.modules.profiles.presentation.mapping import build_catalog

CONTRACTS_DIR = Path(__file__).resolve().parents[4] / "contracts"


def _dump(data: Any) -> str:
    return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def build_contracts() -> dict[str, str]:
    app = create_app(Settings(app_env="development", dev_sandbox_enabled=True))
    return {
        "openapi.json": _dump(app.openapi()),
        "profile-catalog.json": _dump(build_catalog().model_dump(mode="json", by_alias=True)),
    }


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in ("export", "check"):
        sys.stderr.write("usage: python -m cupid_api.contracts export|check\n")
        return 2
    contracts = build_contracts()
    if argv[0] == "export":
        CONTRACTS_DIR.mkdir(parents=True, exist_ok=True)
        for name, content in contracts.items():
            (CONTRACTS_DIR / name).write_text(content, encoding="utf-8")
        sys.stdout.write(f"Wrote {', '.join(contracts)} to {CONTRACTS_DIR}\n")
        return 0
    stale = [
        name
        for name, content in contracts.items()
        if not (CONTRACTS_DIR / name).is_file()
        or (CONTRACTS_DIR / name).read_text(encoding="utf-8") != content
    ]
    if stale:
        sys.stderr.write(f"Stale contracts: {', '.join(stale)}. Run: make contracts\n")
        return 1
    sys.stdout.write("Contracts are up to date.\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
