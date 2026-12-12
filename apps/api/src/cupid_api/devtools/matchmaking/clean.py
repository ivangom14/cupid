"""Remove a synthetic dataset (Phase 5, DEVELOPMENT ONLY).

    python -m cupid_api.devtools.matchmaking.clean --dataset dev [--dry-run] --yes

Deletes ONLY accounts listed in `dev_synthetic_accounts` for the given dataset (their rows go
with them by `ON DELETE CASCADE`) and their photo files. Never touches any other account. After
deleting, the active-pair counters of the surviving partners are recounted.
"""

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.devtools.matchmaking.common import (
    CHUNK,
    GuardError,
    check_dataset,
    check_target,
    load_settings,
    open_db,
)
from cupid_api.modules.matchmaking.application.pairs import recount_active
from cupid_api.modules.photos.infrastructure.storage import LocalFileStorage


async def dataset_ids(session: AsyncSession, dataset: str) -> list[uuid.UUID]:
    rows = await session.execute(
        sa.text("SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d ORDER BY 1"),
        {"d": dataset},
    )
    return [r[0] for r in rows.all()]


async def clean_dataset(
    sm: async_sessionmaker[AsyncSession], dataset: str, media_root: Path, *, apply: bool
) -> dict[str, int]:
    """Count (and, with `apply`, delete) the dataset. Returns accounts/photos/files counts."""
    storage = LocalFileStorage(media_root)
    async with sm() as session:
        ids = await dataset_ids(session, dataset)
        await session.rollback()
    totals = {"accounts": len(ids), "photoRows": 0, "photoFilesRemoved": 0, "partnersRecounted": 0}
    for start in range(0, len(ids), CHUNK):
        chunk = ids[start : start + CHUNK]
        async with sm() as session:
            keys = [
                r[0]
                for r in await session.execute(
                    sa.text("SELECT storage_key FROM profile_photos WHERE account_id = ANY(:ids)"),
                    {"ids": chunk},
                )
            ]
            totals["photoRows"] += len(keys)
            if not apply:
                await session.rollback()
                continue
            partners = [
                r[0]
                for r in await session.execute(
                    sa.text(
                        "SELECT DISTINCT CASE WHEN account_low = ANY(:ids) THEN account_high "
                        "ELSE account_low END FROM matchmaking_pairs "
                        "WHERE account_low = ANY(:ids) OR account_high = ANY(:ids)"
                    ),
                    {"ids": chunk},
                )
            ]
            await session.execute(
                sa.text(
                    "DELETE FROM accounts WHERE id = ANY(:ids) AND id IN "
                    "(SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d)"
                ),
                {"ids": chunk, "d": dataset},
            )
            survivors = sorted(set(partners) - set(chunk))
            if survivors:
                await recount_active(session, survivors)
                totals["partnersRecounted"] += len(survivors)
            await session.commit()
        for key in keys:
            if storage.exists(key, "full") or storage.exists(key, "thumb"):  # type: ignore[arg-type]
                storage.delete(key)
                totals["photoFilesRemoved"] += 1
    return totals


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings(args.database_url)
    target = check_target(settings)
    dataset = check_dataset(args.dataset)
    print(f"Base de datos de destino: {target}")
    async with open_db(settings) as (_engine, sm):
        if args.dry_run or not args.yes:
            totals = await clean_dataset(
                sm, dataset, args.media_root or settings.media_root, apply=False
            )
            print(f"Borraría del dataset {dataset!r}: {totals}")
            print(
                "DRY-RUN: no se ha borrado nada."
                if args.dry_run
                else "Falta --yes: no se ha borrado nada."
            )
            return 0 if args.dry_run else 2
        totals = await clean_dataset(
            sm, dataset, args.media_root or settings.media_root, apply=True
        )
    print(f"Borrado del dataset {dataset!r}: {totals}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.matchmaking.clean")
    p.add_argument("--dataset", required=True)
    p.add_argument("--media-root", type=Path, default=None)
    p.add_argument("--database-url", default=None)
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--yes", action="store_true", help="obligatorio para borrar")
    args = p.parse_args(argv)
    try:
        return asyncio.run(_run(args))
    except GuardError as exc:
        return int(exc.code or 2)


if __name__ == "__main__":
    sys.exit(main())
