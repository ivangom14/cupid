# ruff: noqa: E501, S311  (dev tool: seeded PRNG, long SQL lines, CLI output)
"""Reproducible synthetic database generator (Phase 5, DEVELOPMENT ONLY).

    python -m cupid_api.devtools.matchmaking.seed --users 1000 --seed 7 --dataset dev \
        --no-photo-files --yes

Creates verified accounts with a declared age, current consents (including
`sensitive_profile_data` for those who look for a partner), profiles, search preferences,
interests/lifestyle/traits and photos, marked in `dev_synthetic_accounts (dataset, seed)`, then
refreshes the candidate index through the matchmaking application API. Idempotent by
`(dataset, seed)`: repeating does not duplicate. Writes only with `--yes`; `--dry-run` shows the
plan. Refuses APP_ENV staging/production and databases that do not look like dev/test.
Photos: `--with-photos` (real pipeline, files under MEDIA_ROOT) or `--no-photo-files` (ready rows
WITHOUT files, only for benchmarks: media requests answer 404).
"""

import argparse
import asyncio
import random
import sys
import time
import uuid
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession

from cupid_api.core.config import Settings
from cupid_api.devtools.matchmaking import population as pop
from cupid_api.devtools.matchmaking.common import (
    ANSWERS,
    BIOS,
    CHUNK,
    FIRST_NAMES,
    OCCUPATIONS,
    GuardError,
    Person,
    PhotoFactory,
    check_dataset,
    check_target,
    hash_password,
    index_people_parallel,
    insert_people,
    load_settings,
    open_db,
    spread_join_dates,
    synthetic_id,
    synthetic_password,
    unindexed_seekers,
    utcnow,
)


@dataclass(frozen=True)
class SeedPlan:
    dataset: str
    seed: int
    users: int
    cupid_only: float
    both: float
    cities: int
    city_mode: pop.CityMode
    pref_mode: pop.PrefMode
    photos: str  # files | rows

    @property
    def seeking(self) -> float:
        return round(1 - self.cupid_only - self.both, 6)


async def load_cities(session: AsyncSession, limit: int) -> list[tuple[str, int]]:
    rows = await session.execute(
        sa.text("SELECT id, population FROM localities ORDER BY population DESC, id LIMIT :n"),
        {"n": limit},
    )
    return [(r[0], max(int(r[1]), 1)) for r in rows.all()]


def _pick_city(rng: random.Random, cities: list[tuple[str, int]], mode: str) -> str:
    if mode == "spread":
        return rng.choice(cities)[0]
    if mode == "madrid_dense":
        madrid = next((c for c in cities if c[0] == "28079"), cities[0])
        return madrid[0] if rng.random() < 0.70 else rng.choice(cities)[0]
    return rng.choices(cities, weights=[c[1] for c in cities])[0][0]


def build_people(plan: SeedPlan, cities: list[tuple[str, int]], today: date) -> list[Person]:
    """Deterministic for the plan: the same people, ids and e-mail addresses every time."""
    config = pop.PopulationConfig(
        n_people=plan.users,
        share_cupid_only=plan.cupid_only,
        share_both=plan.both,
        city_mode="spread",
        pref_mode=plan.pref_mode,
    )
    population = pop.generate_population(config, plan.seed, today)
    rng = random.Random(f"seed-people|{plan.dataset}|{plan.seed}")
    out: list[Person] = []
    for n, person in enumerate(population.people):
        facts = person.facts
        city = _pick_city(rng, cities, plan.city_mode)
        if facts is not None:
            birth, gender = facts.birth_date, facts.gender.value
        else:  # Cupid-only: age only (no gender, no preferences, no sensitive data)
            age = max(18, min(70, round(rng.gauss(31, 8))))
            birth = date(today.year - age, today.month, min(today.day, 28))
            gender = None
        interests = tuple(sorted(i.value for i in facts.interests)) if facts else ()
        out.append(
            Person(
                account_id=synthetic_id(plan.dataset, plan.seed, n),
                email=f"mm-{plan.dataset}-{n}@example.com",
                first_name=rng.choice(FIRST_NAMES),
                birth_date=birth,
                city=city,
                cupid=person.cupid,
                seeking=person.seeks,
                gender=gender,
                genders=tuple(sorted(g.value for g in facts.accepted_genders)) if facts else (),
                any_gender=facts.any_gender if facts else False,
                age_min=facts.age_min if facts else 18,
                age_max=facts.age_max if facts else 99,
                km=facts.max_distance_km if facts else 50,
                interests=interests,
                lifestyle=tuple(sorted(i.value for i in facts.lifestyle)) if facts else (),
                traits=tuple(sorted(i.value for i in facts.traits))[:3] if facts else (),
                bio=rng.choice(BIOS),
                occupation=rng.choice(OCCUPATIONS),
                prompts=((("sunday", rng.choice(ANSWERS)),) if rng.random() < 0.5 else ()),
                photos=rng.choices((1, 2, 3, 4), weights=(4, 3, 2, 1))[0] if person.seeks else 0,
                sensitive_consent=person.seeks,
                preferences=person.seeks,
            )
        )
    return out


async def existing_state(
    session: AsyncSession, dataset: str
) -> tuple[int, set[int], set[uuid.UUID]]:
    rows = await session.execute(
        sa.text("SELECT account_id, seed FROM dev_synthetic_accounts WHERE dataset = :d"),
        {"d": dataset},
    )
    data = rows.all()
    return len(data), {int(r[1]) for r in data}, {r[0] for r in data}


async def seed_dataset(
    settings: Settings,
    plan: SeedPlan,
    *,
    password: str,
    media_root: Path,
    log: bool = True,
    index: bool = True,
    concurrency: int = 4,
) -> dict[str, int]:
    """Insert (idempotently) and index. Returns counts. The caller already passed the guards."""
    started = time.monotonic()
    today = utcnow().date()
    async with open_db(settings) as (_engine, sm):
        async with sm() as session:
            count, seeds, have = await existing_state(session, plan.dataset)
            cities = await load_cities(session, plan.cities)
            await session.rollback()
        if seeds and seeds != {plan.seed}:
            raise GuardError(
                f"el dataset {plan.dataset!r} ya existe con seed {sorted(seeds)}; "
                "límpialo (matchmaking-clean) o usa otro --dataset."
            )
        if not cities:
            raise GuardError("la tabla localities está vacía: ejecuta `alembic upgrade head`.")
        people = build_people(plan, cities, today)
        todo = [p for p in people if p.account_id not in have]
        if log:
            print(f"  ya existentes: {count}; a crear: {len(todo)}", flush=True)
        factory = PhotoFactory(media_root) if plan.photos == "files" else None
        if todo:
            password_hash = await hash_password(settings, password)
            now = utcnow()
            for start in range(0, len(todo), CHUNK):
                chunk = todo[start : start + CHUNK]
                async with sm() as session:
                    await insert_people(
                        session,
                        chunk,
                        dataset=plan.dataset,
                        seed=plan.seed,
                        password_hash=password_hash,
                        photos=plan.photos,
                        factory=factory,
                        now=now,
                        rng_seed=f"{plan.dataset}|{plan.seed}|{start}",
                    )
                    await session.commit()
                if log:
                    print(f"  insertadas {min(start + CHUNK, len(todo))}/{len(todo)}", flush=True)
        indexed = 0
        if index:
            async with sm() as session:
                pending = await unindexed_seekers(session, plan.dataset, plan.seed)
                await session.rollback()
            if pending:
                now = utcnow()
                result = await index_people_parallel(settings, pending, now, workers=concurrency)
                indexed = result.get("added", 0)
                async with sm() as session:
                    await spread_join_dates(session, plan.dataset, plan.seed, now, 0.10)
                    await session.commit()
        if log:
            print(f"  índice de candidatos: +{indexed}", flush=True)
    return {
        "created": len(todo),
        "existing": count,
        "indexed": indexed,
        "seconds": int(time.monotonic() - started),
    }


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(
        prog="cupid_api.devtools.matchmaking.seed",
        description="Genera cuentas sintéticas reproducibles (solo desarrollo/pruebas).",
    )
    p.add_argument("--users", type=int, default=1000)
    p.add_argument("--cupid-only", type=float, default=0.10, dest="cupid_only")
    p.add_argument("--both", type=float, default=0.15)
    p.add_argument("--seeking", type=float, default=None, help="resto; se comprueba que suma 1")
    p.add_argument("--cities", type=int, default=25, help="municipios (los N más poblados)")
    p.add_argument("--dense-madrid", action="store_true", help="70 %% en Madrid")
    p.add_argument("--spread", action="store_true", help="municipios uniformes (disperso)")
    p.add_argument("--restrictive", action="store_true", help="preferencias estrechas")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--dataset", default="dev")
    photos = p.add_mutually_exclusive_group()
    photos.add_argument(
        "--with-photos", action="store_true", help="fotos de la demo por el pipeline real"
    )
    photos.add_argument(
        "--no-photo-files",
        action="store_true",
        help="filas `ready` SIN ficheros (solo benchmarks: los medios darán 404)",
    )
    p.add_argument("--media-root", type=Path, default=None)
    p.add_argument("--database-url", default=None)
    p.add_argument("--workers", type=int, default=4, dest="concurrency", help="procesos del índice")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--yes", action="store_true", help="obligatorio para escribir")
    return p.parse_args(argv)


def plan_of(args: argparse.Namespace) -> SeedPlan:
    seeking = args.seeking if args.seeking is not None else 1 - args.cupid_only - args.both
    if args.seeking is not None and abs(args.cupid_only + args.both + seeking - 1) > 0.01:
        raise GuardError("--cupid-only + --both + --seeking deben sumar 1.")
    if seeking < -1e-9 or args.users < 0 or args.cities < 1:
        raise GuardError("parámetros fuera de rango.")
    mode: pop.CityMode = (
        "madrid_dense" if args.dense_madrid else "spread" if args.spread else "realistic"
    )
    if seeking > 0 and not (args.with_photos or args.no_photo_files):
        raise GuardError("elige --with-photos (ficheros reales) o --no-photo-files (benchmarks).")
    return SeedPlan(
        dataset=check_dataset(args.dataset),
        seed=args.seed,
        users=args.users,
        cupid_only=args.cupid_only,
        both=args.both,
        cities=args.cities,
        city_mode=mode,
        pref_mode="restrictive" if args.restrictive else "mixed",
        photos="files" if args.with_photos else "rows",
    )


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings(args.database_url)
    target = check_target(settings)
    plan = plan_of(args)
    media_root = args.media_root or settings.media_root
    print(f"Base de datos de destino: {target}")
    print(
        f"Plan: dataset={plan.dataset!r} seed={plan.seed} usuarios={plan.users} "
        f"(solo Cupido {plan.cupid_only:.0%}, ambos {plan.both:.0%}, buscan {plan.seeking:.0%}) "
        f"ciudades={plan.cities}/{plan.city_mode} preferencias={plan.pref_mode} fotos={plan.photos}"
    )
    if plan.photos == "files":
        print(f"  ficheros de fotos en {media_root}")
    if args.dry_run or not args.yes:
        async with open_db(settings) as (_e, sm), sm() as session:
            count, seeds, _ = await existing_state(session, plan.dataset)
            await session.rollback()
        print(
            f"  existentes en el dataset: {count} (seeds {sorted(seeds)}): se saltarían (idempotente)"
        )
        print(
            "DRY-RUN: no se ha escrito nada."
            if args.dry_run
            else "Falta --yes: no se ha escrito nada."
        )
        return 0 if args.dry_run else 2
    password, generated = synthetic_password()
    counts = await seed_dataset(
        settings, plan, password=password, media_root=media_root, concurrency=args.concurrency
    )
    print(f"Hecho: {counts}")
    if counts["created"] == 0:
        print("Nada nuevo que crear: las contraseñas siguen siendo las de la primera ejecución.")
    elif generated:
        print(f"Contraseña de TODAS las cuentas (se muestra una vez): {password}")
    else:
        print("Contraseña de las cuentas: la de SYNTHETIC_PASSWORD.")
    print(f"Correos: mm-{plan.dataset}-<n>@example.com (n = 0..{plan.users - 1})")
    return 0


def main(argv: list[str] | None = None) -> int:
    return asyncio.run(_run(parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
