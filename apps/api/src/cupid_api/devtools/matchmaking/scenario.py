# ruff: noqa: E501, SIM117  (dev tool: seeded PRNG, long SQL lines, CLI output)

"""Acceptance scenario for the iPhone (Phase 5, DEVELOPMENT ONLY, dataset `escenario`).

    python -m cupid_api.devtools.matchmaking.scenario setup --yes
    python -m cupid_api.devtools.matchmaking.scenario show
    python -m cupid_api.devtools.matchmaking.scenario change-prefs --who Nuria --age-min 40 --yes
    python -m cupid_api.devtools.matchmaking.scenario seeking-off --who Lucía --yes
    python -m cupid_api.devtools.matchmaking.scenario seeking-on  --who Lucía --yes
    python -m cupid_api.devtools.matchmaking.scenario add-candidates --count 6 --yes
    python -m cupid_api.devtools.matchmaking.scenario regenerate --yes
    python -m cupid_api.devtools.matchmaking.scenario reset --yes      # delete + setup

Creates ~22 fictitious people (compatible, incompatible, Cupid-only, both roles, incomplete, with
«Busco pareja» off) with the authorized synthetic demo photos (real pipeline, files under
MEDIA_ROOT), runs the engine and prints the credentials and what each Cupid should (and should not)
see. Changes (preferences, roles, new people) go through the REAL application services
(`ProfileService` + the account-change hub), so the candidate index and the affected pairs are
re-evaluated exactly as in production. Use SYNTHETIC_PASSWORD for a stable, known password.
"""

import argparse
import asyncio
import sys
import uuid
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings
from cupid_api.devtools.matchmaking.clean import clean_dataset
from cupid_api.devtools.matchmaking.common import (
    GuardError,
    Person,
    PhotoFactory,
    check_target,
    hash_password,
    index_people,
    insert_people,
    load_settings,
    make_context,
    open_db,
    synthetic_id,
    synthetic_password,
    utcnow,
)
from cupid_api.main import create_app
from cupid_api.modules.matchmaking.application.generation import run_generation
from cupid_api.modules.profiles.application import matchmaking_facts as facts_api
from cupid_api.modules.profiles.application.service import ProfileService
from cupid_api.modules.profiles.domain.rules import RawPreferences

DATASET = "escenario"
SEED = 1
MADRID, GETAFE, ALCOBENDAS, BARCELONA, SEVILLA = "28079", "28065", "28006", "08019", "41091"
EXTRA_NAMES = ("Ariadna", "Bruno", "Clara", "Dídac", "Emma", "Fermín", "Gala", "Iván")


@dataclass(frozen=True)
class Spec:
    name: str
    age: int
    gender: str | None
    city: str
    identity: str | None  # demo photo identity (None: no photos)
    role: str  # cupid | both | seeker | off | incomplete | noconsent
    genders: tuple[str, ...] = ()
    any_gender: bool = False
    age_min: int = 25
    age_max: int = 45
    km: int = 60
    interests: tuple[str, ...] = ("running", "books", "hiking")
    note: str = ""


_W, _M = ("woman",), ("man",)
ROSTER: tuple[Spec, ...] = (
    # --- Cupids that cannot be candidates, and one with the role switched off
    Spec("Carlos", 33, None, MADRID, None, "cupid", note="solo Cupido"),
    Spec("Lucas", 38, None, GETAFE, None, "cupid", note="solo Cupido"),
    Spec("Darío", 34, "man", MADRID, "marcos", "off", _W, note="Cupido; «Busco pareja» desactivado"),
    Spec("Inés", 30, "woman", MADRID, None, "incomplete", _M, note="Cupido; busca pareja pero sin foto"),
    Spec("Sofía", 31, None, MADRID, "sara", "noconsent", note="busca pareja sin consentimiento sensible"),
    # --- Compatible core in the Madrid area (both roles for Nuria and Diego)
    Spec("Nuria", 29, "woman", MADRID, "nuria", "both", _M, age_min=27, age_max=45, interests=("running", "books", "indie_film")),
    Spec("Lucía", 29, "woman", GETAFE, "lucia", "seeker", _M, age_min=27, age_max=45, interests=("books", "tapas")),
    Spec("Rocío", 26, "woman", ALCOBENDAS, "rocio", "seeker", _M, age_min=24, age_max=30, note="solo hombres de 24-30"),
    Spec("Irene", 28, "woman", MADRID, "irene", "seeker", any_gender=True, age_min=24, age_max=40, note="«cualquiera» explícito"),
    Spec("Sara", 35, "woman", MADRID, "sara", "seeker", _M, age_min=30, age_max=40, km=30),
    Spec("Diego", 34, "man", MADRID, "diego", "both", _W, age_min=24, age_max=40, interests=("running", "baking")),
    Spec("Javier", 42, "man", GETAFE, "javier", "seeker", _W, age_min=25, age_max=45),
    Spec("Hugo", 31, "man", MADRID, "hugo", "seeker", _W, age_min=24, age_max=40, interests=("series", "books")),
    Spec("Álvaro", 28, "man", ALCOBENDAS, "alvaro", "seeker", _W, age_min=24, age_max=36),
    Spec("Marcos", 33, "man", MADRID, "marcos", "seeker", _W, age_min=26, age_max=40),
    # --- Compatible among themselves only
    Spec("Gema", 31, "woman", MADRID, "lucia", "seeker", _W, age_min=25, age_max=40, note="solo mujeres"),
    Spec("Olga", 30, "woman", GETAFE, "nuria", "seeker", _W, age_min=25, age_max=40, note="solo mujeres"),
    Spec("Berta", 30, "woman", BARCELONA, "irene", "seeker", _M, age_min=25, age_max=40, km=50, note="Barcelona"),
    Spec("Biel", 31, "man", BARCELONA, "hugo", "seeker", _W, age_min=25, age_max=40, km=50, note="Barcelona"),
    # --- Compatible with nobody
    Spec("Pedro", 55, "man", MADRID, "javier", "seeker", _W, age_min=45, age_max=60, note="edad: nadie encaja"),
    Spec("Paco", 32, "man", SEVILLA, "diego", "seeker", _W, age_min=25, age_max=40, km=40, note="distancia: nadie cerca"),
)  # fmt: skip


def person_of(spec: Spec, n: int, today: date) -> Person:
    seeking = spec.role in ("both", "seeker", "incomplete", "noconsent")
    cupid = spec.role in ("cupid", "both", "off", "incomplete")
    complete_data = spec.role not in ("cupid", "noconsent")
    photos = 3 if spec.identity and spec.role not in ("incomplete",) else 0
    return Person(
        account_id=synthetic_id(DATASET, SEED, n),
        email=f"mm-{DATASET}-{n}@example.com",
        first_name=spec.name,
        birth_date=date(today.year - spec.age, today.month, min(today.day, 28)),
        city=spec.city,
        cupid=cupid,
        seeking=seeking,
        gender=spec.gender if complete_data else None,
        genders=spec.genders if complete_data else (),
        any_gender=spec.any_gender if complete_data else False,
        age_min=spec.age_min,
        age_max=spec.age_max,
        km=spec.km,
        interests=spec.interests if spec.role != "cupid" else (),
        lifestyle=("regular_exercise",) if spec.role not in ("cupid",) else (),
        bio=f"Persona ficticia del escenario ({spec.note or 'compatible'}).",
        occupation="Docente",
        prompts=(("sunday", "Un paseo largo y una cena improvisada."),),
        photos=photos,
        sensitive_consent=complete_data,
        preferences=complete_data and bool(spec.genders or spec.any_gender),
        identity=spec.identity,
    )


@dataclass
class Report:
    rows: list[tuple[str, str, str, str]] = field(default_factory=list)


# ------------------------------------------------------------------------------- operations
async def run_engine(
    sm: async_sessionmaker[AsyncSession], settings: Settings, passes: int = 12
) -> dict[str, int]:
    ctx = make_context(settings)
    created = 0
    seeds = 0
    for _ in range(passes):
        report = await run_generation(sm, ctx, utcnow(), max_seeds=200, reconcile=False)
        created += report.pairs_created + report.pairs_reactivated
        seeds += report.seeds
        if report.pairs_created + report.pairs_reactivated == 0:
            break
    return {"seeds": seeds, "pairs": created}


async def ids_by_name(session: AsyncSession) -> dict[str, uuid.UUID]:
    rows = await session.execute(
        sa.text(
            "SELECT p.first_name, p.account_id FROM profiles p JOIN dev_synthetic_accounts d "
            "ON d.account_id = p.account_id WHERE d.dataset = :d"
        ),
        {"d": DATASET},
    )
    return {r[0]: r[1] for r in rows.all()}


async def setup(settings: Settings, password: str, *, media_root: Path) -> dict[str, int]:
    today = utcnow().date()
    async with open_db(settings) as (_e, sm):
        async with sm() as session:
            have = {
                r[0]
                for r in await session.execute(
                    sa.text("SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d"),
                    {"d": DATASET},
                )
            }
            await session.rollback()
        people = [person_of(spec, n, today) for n, spec in enumerate(ROSTER)]
        todo = [p for p in people if p.account_id not in have]
        if todo:
            factory = PhotoFactory(media_root)
            async with sm() as session:
                await insert_people(
                    session,
                    todo,
                    dataset=DATASET,
                    seed=SEED,
                    password_hash=await hash_password(settings, password),
                    photos="files",
                    factory=factory,
                    now=utcnow(),
                    rng_seed=DATASET,
                )
                await session.commit()
        ctx = make_context(settings)
        await index_people(sm, ctx, [p.account_id for p in people], utcnow(), concurrency=1)
        engine = await run_engine(sm, settings)
    return {"created": len(todo), "existing": len(have), **engine}


async def show(settings: Settings, password_known: str | None) -> None:
    today = utcnow().date()
    async with open_db(settings) as (_e, sm):
        async with sm() as session:
            names = await ids_by_name(session)
            facts = await facts_api.candidate_facts_many(session, list(names.values()), today)
            visible = {n: i for n, i in names.items() if i in facts}
            pairs = await session.execute(
                sa.text(
                    "SELECT a.first_name, b.first_name, mp.bucket FROM matchmaking_pairs mp "
                    "JOIN profiles a ON a.account_id = mp.account_low "
                    "JOIN profiles b ON b.account_id = mp.account_high "
                    "JOIN dev_synthetic_accounts d ON d.account_id = mp.account_low AND d.dataset = :d "
                    "JOIN dev_synthetic_accounts e ON e.account_id = mp.account_high AND e.dataset = :d "
                    "WHERE mp.status = 'active' ORDER BY 1, 2"
                ),
                {"d": DATASET},
            )
            active = [(r[0], r[1], r[2]) for r in pairs.all()]
            cupids = [
                r[0]
                for r in await session.execute(
                    sa.text(
                        "SELECT p.first_name FROM profiles p JOIN dev_synthetic_accounts d "
                        "ON d.account_id = p.account_id WHERE d.dataset = :d AND p.is_cupid "
                        "ORDER BY 1"
                    ),
                    {"d": DATASET},
                )
            ]
            await session.rollback()
    print(
        f"\nEscenario {DATASET!r}: correos mm-{DATASET}-<n>@example.com; contraseña: "
        f"{password_known or '(la de la primera ejecución / SYNTHETIC_PASSWORD)'}\n"
    )
    print(f"{'n':>2}  {'Nombre':<8} {'Correo':<28} {'Rol':<11} {'Visible':<8} Nota")
    for n, spec in enumerate(ROSTER):
        email = f"mm-{DATASET}-{n}@example.com"
        role = {
            "cupid": "Cupido",
            "both": "Ambos",
            "seeker": "Busca",
            "off": "Cupido*",
            "incomplete": "Cupido+inc.",
            "noconsent": "Busca s/cons.",
        }[spec.role]
        flag = "sí" if spec.name in visible else "no"
        print(f"{n:>2}  {spec.name:<8} {email:<28} {role:<11} {flag:<8} {spec.note}")
    print("\nParejas activas ahora (nombre de pila, solo para verificar; la app no muestra más):")
    for a, b, bucket in active:
        print(f"  {a} + {b}  [{bucket}]")
    print(f"  total: {len(active)}")
    print("\nCupidos con los que entrar en el iPhone:", ", ".join(cupids))
    print(
        "Qué debe verse: parejas de la lista; nunca el propio Cupido en sus parejas; "
        "Pedro, Paco, Inés, Sofía y Darío no aparecen (incompatibles o no visibles)."
    )


# ----------------------------------------------------------------------- real-service changes
def _service(app: object, session: AsyncSession) -> ProfileService:
    state = app.state  # type: ignore[attr-defined]
    return ProfileService(
        session, state.identity.clock.now, state.profile_photos, state.account_changes
    )


async def change_prefs(settings: Settings, who: str, args: argparse.Namespace) -> None:
    app = create_app(settings)
    try:
        async with app.state.sessionmaker() as session:
            account_id = (await ids_by_name(session)).get(who)
            if account_id is None:
                raise GuardError(f"no existe {who!r} en el escenario.")
            current = (await _service(app, session).get_profile(account_id)).profile.preferences
            if current is None:
                raise GuardError(f"{who} no tiene preferencias.")
            raw = RawPreferences(
                genders=[g.value for g in current.genders]
                if args.genders is None
                else args.genders,
                age_min=args.age_min if args.age_min is not None else current.age_min,
                age_max=args.age_max if args.age_max is not None else current.age_max,
                max_distance_km=args.km if args.km is not None else current.max_distance_km,
                any_gender=current.any_gender and args.genders is None,
            )
            await _service(app, session).set_preferences(account_id, raw, None)
        print(f"Preferencias de {who} actualizadas (ProfileService; parejas reevaluadas): {raw}")
    finally:
        await app.state.engine.dispose()


async def set_seeking(settings: Settings, who: str, seeking: bool) -> None:
    app = create_app(settings)
    try:
        async with app.state.sessionmaker() as session:
            account_id = (await ids_by_name(session)).get(who)
            if account_id is None:
                raise GuardError(f"no existe {who!r} en el escenario.")
            await _service(app, session).set_roles(account_id, True, seeking)
        print(f"{who}: «Busco pareja» {'activado' if seeking else 'desactivado'} (ProfileService).")
    finally:
        await app.state.engine.dispose()


async def add_candidates(settings: Settings, count: int, password: str, media_root: Path) -> None:
    today = utcnow().date()
    app = create_app(settings)
    try:
        async with app.state.sessionmaker() as session:
            used = await session.scalar(
                sa.text("SELECT count(*) FROM dev_synthetic_accounts WHERE dataset = :d"),
                {"d": DATASET},
            )
            names = set((await ids_by_name(session)).keys())
        start = int(used or 0)
        fresh = [n for n in EXTRA_NAMES if n not in names][:count]
        people: list[Person] = []
        for offset, name in enumerate(fresh):
            woman = offset % 2 == 0
            spec = Spec(
                name, 29 + offset, "woman" if woman else "man", MADRID,
                ("lucia", "nuria", "irene")[offset % 3] if woman else ("hugo", "diego", "alvaro")[offset % 3],
                "seeker", _M if woman else _W, age_min=24, age_max=42, note="candidato nuevo",
            )  # fmt: skip
            people.append(person_of(spec, start + offset, today))
        if not people:
            print("No quedan nombres nuevos (máx. 8 candidatos extra).")
            return
        async with app.state.sessionmaker() as session:
            await insert_people(
                session, people, dataset=DATASET, seed=SEED,
                password_hash=await hash_password(settings, password), photos="files",
                factory=PhotoFactory(media_root), now=utcnow(), rng_seed=f"{DATASET}-extra{start}",
            )  # fmt: skip
            await session.commit()
        for person in people:  # publish through the hub, like a real profile change
            async with app.state.sessionmaker() as session:
                await app.state.account_changes.publish(session, person.account_id, "profile")
                await session.commit()
        print(f"Contraseña de las cuentas nuevas: {password}")
        print(
            f"Añadidos {len(people)} candidatos: {', '.join(p.first_name or '' for p in people)} "
            f"(correos mm-{DATASET}-{start}…). Ejecuta `regenerate` para crear sus parejas."
        )
    finally:
        await app.state.engine.dispose()


# ------------------------------------------------------------------------------------- CLI
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.matchmaking.scenario")
    p.add_argument("--database-url", default=None)
    p.add_argument("--media-root", type=Path, default=None)
    sub = p.add_subparsers(dest="command", required=True)
    for name in (
        "setup",
        "reset",
        "regenerate",
        "show",
        "add-candidates",
        "change-prefs",
        "seeking-off",
        "seeking-on",
    ):
        sp = sub.add_parser(name)
        sp.add_argument("--yes", action="store_true", help="obligatorio para escribir")
        if name in ("change-prefs", "seeking-off", "seeking-on"):
            sp.add_argument("--who", required=True, help="nombre de pila (p. ej. Nuria)")
        if name == "change-prefs":
            sp.add_argument("--age-min", type=int)
            sp.add_argument("--age-max", type=int)
            sp.add_argument("--km", type=int)
            sp.add_argument(
                "--genders", nargs="*", choices=["woman", "man", "nonbinary", "another"]
            )
        if name == "add-candidates":
            sp.add_argument("--count", type=int, default=4)
    return p.parse_args(argv)


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings(args.database_url)
    print(f"Base de datos de destino: {check_target(settings)}")
    media_root = args.media_root or settings.media_root
    if args.command != "show" and not args.yes:
        print("Falta --yes: no se ha hecho nada.")
        return 2
    password, generated = synthetic_password()
    if args.command in ("setup", "reset"):
        if args.command == "reset":
            async with open_db(settings) as (_e, sm):
                print("Borrado:", await clean_dataset(sm, DATASET, media_root, apply=True))
        result = await setup(settings, password, media_root=media_root)
        print("Escenario:", result)
        await show(settings, password if generated or os_has_password() else None)
        if result["created"]:
            print(
                f"\nContraseña de las cuentas (se muestra una vez): {password}"
                if generated
                else "\nContraseña: la de SYNTHETIC_PASSWORD."
            )
    elif args.command == "show":
        await show(settings, None)
    elif args.command == "regenerate":
        async with open_db(settings) as (_e, sm):
            print("Generación:", await run_engine(sm, settings))
    elif args.command == "change-prefs":
        await change_prefs(settings, args.who, args)
    elif args.command == "seeking-off":
        await set_seeking(settings, args.who, False)
    elif args.command == "seeking-on":
        await set_seeking(settings, args.who, True)
    elif args.command == "add-candidates":
        await add_candidates(settings, args.count, password, media_root)
    return 0


def os_has_password() -> bool:
    import os

    return bool(os.environ.get("SYNTHETIC_PASSWORD"))


def main(argv: list[str] | None = None) -> int:
    return asyncio.run(_run(parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())
