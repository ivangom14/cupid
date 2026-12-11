"""Operations CLI: `python -m cupid_api.modules.photos.cli maintenance|check`.

`maintenance` applies the housekeeping once; `check` only reports (no changes). Both print counts
only (never paths, keys or ids) and use the configured DATABASE_URL and MEDIA_ROOT.
`check` exits with 1 when `ready` rows have no files (restore/consistency problem).
"""

import argparse
import asyncio
import json
import sys

from cupid_api.core.config import get_settings
from cupid_api.core.db import create_engine, create_sessionmaker
from cupid_api.modules.identity.infrastructure import models as _identity_models  # noqa: F401
from cupid_api.modules.identity.infrastructure.clock import SystemClock
from cupid_api.modules.photos.application.maintenance import run_photo_maintenance
from cupid_api.modules.photos.infrastructure.storage import LocalFileStorage


async def _run(command: str) -> int:
    settings = get_settings()
    engine = create_engine(settings)
    try:
        report = await run_photo_maintenance(
            create_sessionmaker(engine),
            LocalFileStorage(settings.media_root),
            settings,
            SystemClock().now(),
            apply=command == "maintenance",
        )
    finally:
        await engine.dispose()
    sys.stdout.write(f"{command}: {json.dumps(report.as_counts(), sort_keys=True)}\n")
    if not report.ran:
        return 0  # another instance is running it
    return 1 if command == "check" and report.missing_files else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cupid_api.modules.photos.cli")
    parser.add_argument("command", choices=["maintenance", "check"])
    return asyncio.run(_run(parser.parse_args(argv).command))


if __name__ == "__main__":
    sys.exit(main())
