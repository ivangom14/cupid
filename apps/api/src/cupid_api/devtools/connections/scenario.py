# ruff: noqa: E501  (dev tool: long SQL lines, CLI output)
"""Acceptance scenario of the recommendations and matches for the iPhone (Phase 7, DEVELOPMENT ONLY).

    python -m cupid_api.devtools.connections.scenario setup --yes [--extra-cupids 8] [--pre-accept Lucía]
    python -m cupid_api.devtools.connections.scenario show
    python -m cupid_api.devtools.connections.scenario clean --yes   # connections of the dataset only
    python -m cupid_api.devtools.connections.scenario reset --yes   # clean + votes + setup

Builds on the Phase 5/6 dataset `escenario` (`devtools.matchmaking.scenario` + the extra Cupids of
`devtools.evaluations.scenario`): it makes the synthetic Cupids («Cupido1…») vote «¡Flechazo!» on
three compatible pairs through the REAL services until they are `supported`, and lets the real
generation (`generate_for_account`) create the bilateral opportunities. With `--pre-accept Lucía`
the synthetic Lucía has already pressed «Me interesa» (through `decisions.decide`), so you — as
Hugo — complete the mutual acceptance and get the match. Nothing is inserted by hand.

Pairs (people you can log in as; e-mails `mm-escenario-<n>@example.com`):
  Lucía + Hugo    main scenario (mutual acceptance)
  Nuria + Diego   one side declines / expires
  Sara + Marcos   no answer
"""

import argparse
import asyncio
import sys
from pathlib import Path

import sqlalchemy as sa

from cupid_api.core.config import Settings
from cupid_api.devtools.connections.clean import clean_connections
from cupid_api.devtools.connections.seed import (
    DEFAULT_TARGETS,
    ConnSeedResult,
    parse_targets,
    seed_connections,
)
from cupid_api.devtools.evaluations.clean import clean_evaluations
from cupid_api.devtools.evaluations.scenario import add_extra_cupids
from cupid_api.devtools.matchmaking import scenario as mm_scenario
from cupid_api.devtools.matchmaking.clean import clean_dataset
from cupid_api.devtools.matchmaking.common import (
    GuardError,
    check_target,
    load_settings,
    open_db,
    synthetic_password,
)
from cupid_api.devtools.matchmaking.scenario import DATASET

NEEDED_CUPIDS = 6  # `sup-1` needs 5 valid votes; one spare


async def show_connections(settings: Settings) -> None:
    """Operator view (first names only): backed pairs, opportunities, decisions, matches."""
    async with open_db(settings) as (_e, sm), sm() as session:
        rows = (
            await session.execute(
                sa.text(
                    "SELECT a.first_name, b.first_name, coalesce(c.support_state,'pending'), mp.recommendation_lock, "
                    "o.status, o.close_reason, o.expires_at, "
                    "(SELECT state FROM connection_participants x WHERE x.opportunity_id = o.id AND x.account_id = mp.account_low), "
                    "(SELECT state FROM connection_participants x WHERE x.opportunity_id = o.id AND x.account_id = mp.account_high), "
                    "m.status "
                    "FROM matchmaking_pairs mp "
                    "JOIN profiles a ON a.account_id = mp.account_low JOIN profiles b ON b.account_id = mp.account_high "
                    "JOIN dev_synthetic_accounts d ON d.account_id = mp.account_low AND d.dataset = :d "
                    "LEFT JOIN evaluation_pair_cycles c ON c.pair_id = mp.id AND c.cycle = mp.evaluation_cycle "
                    "LEFT JOIN connection_opportunities o ON o.pair_id = mp.id "
                    "LEFT JOIN matches m ON m.opportunity_id = o.id "
                    "WHERE mp.status = 'active' AND (c.support_state = 'supported' OR o.id IS NOT NULL) ORDER BY 1, 2"
                ),
                {"d": DATASET},
            )
        ).all()
        await session.rollback()
    print("\nParejas respaldadas / con oportunidad (primeros nombres; solo para el operador):")
    print(
        f"  {'Pareja':<18} {'Respaldo':<11} {'Opor.':<8} {'1ª pers.':<11} {'2ª pers.':<11} {'Match':<8} Bloqueo"
    )
    for a, b, support, lock, status, _reason, _exp, s_low, s_high, match in rows:
        print(
            f"  {a + ' + ' + b:<18} {support:<11} {status or '-':<8} {s_low or '-':<11} {s_high or '-':<11} "
            f"{match or '-':<8} {lock or '-'}"
        )
    if not rows:
        print("  (ninguna: ejecuta make connections-scenario)")


INSTRUCTIONS = """
Qué probar en el iPhone (cuentas mm-escenario-<n>@example.com; la contraseña es SYNTHETIC_PASSWORD o la mostrada al crear):
  1. «Para ti» como Hugo (Busco pareja): aparece Lucía (recomendación comunitaria). «Me interesa» → «Le avisaremos si también le interesas».
     Si ejecutaste con --pre-accept Lucía, al aceptar tú sale ¡Habéis conectado! y Lucía lo ve al abrir la app (Perfil → Mis conexiones).
  2. Sin --pre-accept: entra como Lucía (acepta) y como Hugo (acepta) — la 2ª aceptación crea el match; la 1ª lo ve al volver.
  3. Nuria + Diego: descarta con uno y acepta con el otro: el que acepta nunca se entera (solo caduca a los 14 días).
  4. Sara + Marcos: déjala sin responder y comprueba `make connections-stats`.
  5. Deshacer (10 min), «Retirar interés» y «Recuperar» en Revisadas; «Finalizar conexión» en Mis conexiones.
  6. Cupidos: entra como Cupido1…; Perfil → «Mi impacto» (contribuciones, sin datos de las personas).
  7. Operador: `make connections-scenario-show`, `make connections-stats`, `make connections-reconcile`.
  8. Limpiar solo conexiones sintéticas: `make connections-clean` (simulacro) y `make connections-clean CONFIRM=yes`.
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
            print("Conexiones borradas:", await clean_connections(sm, DATASET, apply=True))
            if args.command == "reset":
                print("Votos borrados:", await clean_evaluations(settings, sm, DATASET, apply=True))
                # Assignments stay `completed` after the votes go; only a dataset reset gives the
                # Cupids their pairs back (the Phase 6 `reset` does the same).
                print(
                    "Borrado matchmaking:", await clean_dataset(sm, DATASET, media_root, apply=True)
                )
    if args.command in ("setup", "reset"):
        result = await mm_scenario.setup(settings, password, media_root=media_root)
        print("Escenario base:", result)
        created = await add_extra_cupids(
            settings, max(args.extra_cupids, NEEDED_CUPIDS), password, media_root
        )
        print(f"Cupidos extra nuevos: {created}")
        outcome: ConnSeedResult = await seed_connections(
            settings,
            DATASET,
            (*DEFAULT_TARGETS, *parse_targets(args.also_target or []))
            if args.also_target
            else DEFAULT_TARGETS,
            pre_accept=tuple(args.pre_accept),
            pre_decline=tuple(args.pre_decline),
        )
        print("Respaldo, oportunidades y decisiones:", outcome.as_dict())
        await show_connections(settings)
        print(INSTRUCTIONS)
        if created or result["created"]:
            print(
                f"Contraseña de las cuentas nuevas: {password}"
                if generated
                else "Contraseña: la de SYNTHETIC_PASSWORD."
            )
    elif args.command == "show":
        await show_connections(settings)
        print(INSTRUCTIONS)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.connections.scenario")
    p.add_argument("--database-url", default=None)
    p.add_argument("--media-root", type=Path, default=None)
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("setup", "reset", "clean", "show"):
        sp = sub.add_parser(name)
        sp.add_argument("--yes", action="store_true", help="obligatorio para escribir")
        if name in ("setup", "reset"):
            sp.add_argument("--extra-cupids", type=int, default=8, help="Cupidos extra (mín. 6)")
            sp.add_argument("--pre-accept", action="append", default=[], help="p. ej. Lucía")
            sp.add_argument("--pre-decline", action="append", default=[])
            sp.add_argument(
                "--also-target", action="append", default=[], help="pareja extra «Nombre:Nombre»"
            )
    try:
        return asyncio.run(_run(p.parse_args(argv)))
    except GuardError as exc:
        return int(exc.code or 2)


if __name__ == "__main__":
    sys.exit(main())
