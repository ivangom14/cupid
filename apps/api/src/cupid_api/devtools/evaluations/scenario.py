# ruff: noqa: E501  (dev tool: long SQL lines, CLI output)
"""Acceptance scenario of the evaluations for the iPhone (Phase 6, DEVELOPMENT ONLY).

    python -m cupid_api.devtools.evaluations.scenario setup --yes [--extra-cupids 6] [--prefill 4]
    python -m cupid_api.devtools.evaluations.scenario show
    python -m cupid_api.devtools.evaluations.scenario clean --yes     # votes of the dataset only
    python -m cupid_api.devtools.evaluations.scenario reset --yes     # clean + matchmaking reset + setup

Builds on the Phase 5 dataset `escenario` (`devtools.matchmaking.scenario`: ~21 fictitious people
with demo photos, the engine run): it adds N extra Cupid-only accounts («Cupido1»…, marked in
`dev_synthetic_accounts`) and lets `--prefill` of them vote with the REAL services (`top_up` +
`record_evaluation`, see `seed.py`), so several pairs already hold some votes. The people you log in
as on the phone (Carlos, Lucas, Nuria, Diego…) then reach the support threshold on those pairs.
Everything is fictitious; the password is `SYNTHETIC_PASSWORD` (or shown once).
"""

import argparse
import asyncio
import sys
import uuid
from datetime import date
from pathlib import Path

import sqlalchemy as sa

from cupid_api.core.config import Settings
from cupid_api.devtools.evaluations.clean import clean_evaluations
from cupid_api.devtools.evaluations.seed import EvalPlan, seed_evaluations
from cupid_api.devtools.matchmaking import scenario as mm_scenario
from cupid_api.devtools.matchmaking.clean import clean_dataset
from cupid_api.devtools.matchmaking.common import (
    GuardError,
    PhotoFactory,
    check_target,
    hash_password,
    index_people,
    insert_people,
    load_settings,
    make_context,
    open_db,
    synthetic_password,
    utcnow,
)
from cupid_api.devtools.matchmaking.scenario import DATASET, SEED, Spec, person_of

EXTRA_BASE = 100  # accounts mm-escenario-100… (the Phase 5 roster uses 0..20, its extras 21..)
MAX_EXTRA = 12


async def add_extra_cupids(settings: Settings, count: int, password: str, media_root: Path) -> int:
    """Idempotently create `count` Cupid-only accounts «Cupido1..N» (marked, index 100+)."""
    today: date = utcnow().date()
    people = []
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
        for k in range(min(count, MAX_EXTRA)):
            spec = Spec(
                f"Cupido{k + 1}",
                30 + k,
                None,
                mm_scenario.MADRID,
                None,
                "cupid",
                note="Cupido extra",
            )
            person = person_of(spec, EXTRA_BASE + k, today)
            if person.account_id not in have:
                people.append(person)
        if people:
            async with sm() as session:
                await insert_people(
                    session, people, dataset=DATASET, seed=SEED,
                    password_hash=await hash_password(settings, password), photos="rows",
                    factory=PhotoFactory(media_root), now=utcnow(), rng_seed=f"{DATASET}-cupids",
                )  # fmt: skip
                await session.commit()
            ctx = make_context(settings)
            await index_people(sm, ctx, [p.account_id for p in people], utcnow(), concurrency=1)
    return len(people)


async def show_votes(settings: Settings) -> None:
    """Operator view (first names only, like the Phase 5 `show`): pairs, votes and state."""
    async with open_db(settings) as (_e, sm), sm() as session:
        rows = (
            await session.execute(
                sa.text(
                    "SELECT a.first_name, b.first_name, mp.evaluation_cycle, mp.evaluation_open, "
                    "coalesce(c.fits,0), coalesce(c.no_fits,0), coalesce(c.support_state,'pending'), "
                    "(SELECT string_agg(DISTINCT cp.first_name, ',') FROM matchmaking_assignments x "
                    " JOIN profiles cp ON cp.account_id = x.cupid_account_id "
                    " WHERE x.pair_id = mp.id AND x.status IN ('assigned','delivered','viewed')) AS open_for "
                    "FROM matchmaking_pairs mp "
                    "JOIN profiles a ON a.account_id = mp.account_low JOIN profiles b ON b.account_id = mp.account_high "
                    "JOIN dev_synthetic_accounts d ON d.account_id = mp.account_low AND d.dataset = :d "
                    "LEFT JOIN evaluation_pair_cycles c ON c.pair_id = mp.id AND c.cycle = mp.evaluation_cycle "
                    "WHERE mp.status = 'active' ORDER BY coalesce(c.valid_count,0) DESC, 1, 2"
                ),
                {"d": DATASET},
            )
        ).all()
        totals = (
            await session.execute(
                sa.text(
                    "SELECT count(*), count(*) FILTER (WHERE decision='fit') FROM evaluations e "
                    "JOIN dev_synthetic_accounts d ON d.account_id = e.cupid_account_id AND d.dataset = :d"
                ),
                {"d": DATASET},
            )
        ).one()
        await session.rollback()
    print(f"\nVotos de Cupidos del escenario: {totals[0]} ({totals[1]} Flechazos)")
    print("\nParejas activas (primeros nombres; solo para el operador, la app no muestra esto):")
    print(f"  {'Pareja':<22} {'F/N':<6} {'Estado':<14} {'Recoge':<7} Abierta para")
    for a, b, _cycle, open_, fits, no_fits, state, open_for in rows[:40]:
        print(
            f"  {a + ' + ' + b:<22} {fits}/{no_fits:<4} {state:<14} {'sí' if open_ else 'no':<7} {open_for or '-'}"
        )
    print(f"  total: {len(rows)} (se muestran las 40 con más votos)")


INSTRUCTIONS = """
Qué probar en el iPhone (entra como Carlos, Lucas, Nuria, Diego o Cupido1..N; correos mm-escenario-<n>@example.com):
  1. Votar: «¡Flechazo!» o «No encajan» en una pareja; el contador de «Mi actividad» (Perfil) sube +1 y solo tras la confirmación.
  2. Repetir: cierra y reabre la app, o vuelve a pulsar sobre la misma pareja: no se duplica (el contador no vuelve a subir).
  3. Segundo Cupido: entra con otra cuenta; si le toca la misma pareja, su voto cuenta aparte (no ve el de nadie).
  4. Agregados (en el servidor, nunca en la app):   make evaluations-stats      y    make evaluations-reconcile
     La pareja con más votos: `make evaluations-scenario-show`.
  5. Umbral: política por defecto = 5 evaluaciones mínimas, 3 Flechazos y límite inferior de Wilson ≥ 0,6 (5/5 Flechazos la respalda).
     Cuando una pareja llega a `supported`/`not_supported`/`inconclusive` deja de asignarse (columna «Recoge» = no).
  6. Invalidación (pareja ya asignada a alguien):
        make matchmaking-scenario-prefs WHO=Nuria ARGS="--age-min 70 --age-max 90"
        make matchmaking-scenario-seeking-off WHO=Lucía
     y el voto sobre esa pareja da «Esta pareja ya no está disponible» (410). El retiro del consentimiento sensible se hace
     desde la app con la cuenta de un miembro de la pareja (Ajustes > Privacidad).
  7. Persistencia: reinicia la API (`make api`): actividad y agregados siguen iguales; `make evaluations-reconcile` no debe dar diferencias.
  8. Limpiar solo los votos sintéticos: `make evaluations-clean` (simulacro) y `make evaluations-clean CONFIRM=yes`.
"""


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings(args.database_url)
    print(f"Base de datos de destino: {check_target(settings)}")
    media_root = args.media_root or settings.media_root
    if args.command != "show" and not args.yes:
        print("Falta --yes: no se ha hecho nada.")
        return 2
    password, generated = synthetic_password()
    if args.command in ("clean", "reset"):
        async with open_db(settings) as (_e, sm):
            print("Votos borrados:", await clean_evaluations(settings, sm, DATASET, apply=True))
            if args.command == "reset":
                # Votes first: deleting a Cupid account that still has votes is refused by a CHECK.
                print(
                    "Borrado matchmaking:", await clean_dataset(sm, DATASET, media_root, apply=True)
                )
    if args.command in ("setup", "reset"):
        result = await mm_scenario.setup(settings, password, media_root=media_root)
        print("Escenario base:", result)
        created = await add_extra_cupids(settings, args.extra_cupids, password, media_root)
        print(f"Cupidos extra nuevos: {created}")
        if args.prefill > 0:
            only = await _extra_ids(settings, min(args.prefill, args.extra_cupids))
            plan = EvalPlan(DATASET, SEED, len(only), args.votes, 0.7, 2, tuple(only))
            print("Votos sintéticos previos:", (await seed_evaluations(settings, plan)).as_dict())
        await show_votes(settings)
        print(INSTRUCTIONS)
        if created or result["created"]:
            print(
                f"Contraseña de las cuentas nuevas: {password}"
                if generated
                else "Contraseña: la de SYNTHETIC_PASSWORD."
            )
    elif args.command == "show":
        await show_votes(settings)
        print(INSTRUCTIONS)
    return 0


async def _extra_ids(settings: Settings, n: int) -> list[uuid.UUID]:
    async with open_db(settings) as (_e, sm), sm() as session:
        rows = await session.execute(
            sa.text(
                "SELECT p.account_id FROM profiles p JOIN dev_synthetic_accounts d ON d.account_id = p.account_id "
                "WHERE d.dataset = :d AND p.first_name LIKE 'Cupido%' ORDER BY p.first_name LIMIT :n"
            ),
            {"d": DATASET, "n": n},
        )
        ids = [r[0] for r in rows.all()]
        await session.rollback()
    return ids


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.evaluations.scenario")
    p.add_argument("--database-url", default=None)
    p.add_argument("--media-root", type=Path, default=None)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("setup", "reset", "clean", "show"):
        sp = sub.add_parser(name)
        sp.add_argument("--yes", action="store_true", help="obligatorio para escribir")
        if name in ("setup", "reset"):
            sp.add_argument(
                "--extra-cupids", type=int, default=6, help="Cupidos extra «CupidoN» (máx. 12)"
            )
            sp.add_argument(
                "--prefill", type=int, default=4, help="cuántos de ellos votan ya (0 = ninguno)"
            )
            sp.add_argument(
                "--votes", type=int, default=8, help="votos de cada Cupido extra que vota"
            )
    try:
        return asyncio.run(_run(p.parse_args(argv)))
    except GuardError as exc:
        return int(exc.code or 2)


if __name__ == "__main__":
    sys.exit(main())
