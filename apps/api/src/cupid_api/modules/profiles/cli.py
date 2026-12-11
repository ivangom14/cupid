"""Maintenance commands of the profiles module.

python -m cupid_api.modules.profiles.cli localities-sync
"""

import argparse
import sys
from collections.abc import Sequence

import sqlalchemy as sa

from cupid_api.core.config import get_settings
from cupid_api.modules.profiles.infrastructure.localities_loader import sync_localities


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cupid_api.modules.profiles.cli")
    parser.add_argument("command", choices=["localities-sync"])
    args = parser.parse_args(argv)
    if args.command == "localities-sync":
        engine = sa.create_engine(get_settings().database_url.get_secret_value())
        try:
            with engine.begin() as connection:
                count = sync_localities(connection)
        finally:
            engine.dispose()
        print(f"localities synchronised: {count}", file=sys.stderr)
        return 0
    return 2  # pragma: no cover


if __name__ == "__main__":
    raise SystemExit(main())
