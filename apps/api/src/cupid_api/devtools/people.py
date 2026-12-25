# ruff: noqa: E501  (dev tool: long SQL lines, CLI output)
"""Test people for the owner's own test accounts (DEVELOPMENT ONLY, dataset `personas`).

    python -m cupid_api.devtools.people setup --count 20 --para "yo@example.com,otra@example.com" --yes
    python -m cupid_api.devtools.people show [--para …]
    python -m cupid_api.devtools.people clean [--yes]              # dataset `personas` (dry-run without --yes)
    python -m cupid_api.devtools.people purge-dataset escenario [--yes]   # e.g. the old mm-escenario-<n>

`setup` creates COUNT fictitious people with readable e-mails (`maria1@…`, `javier1@…`,
`elena1@…`, …, then `maria2@…`), all with SYNTHETIC_PASSWORD, complete profiles, both roles
(Cupido + «Busco pareja»), the authorized demo photos and broad preferences (any gender, any age,
maximum distance), placed in the municipality of the first `--para` account. Then, ONLY through
the real services:

1. the engine creates their pairs (among them and with the `--para` accounts that are complete
   candidates), so they appear in those accounts' Cupido tab;
2. the synthetic people vote «¡Flechazo!» on every pair of a `--para` account with one of them
   (`top_up` + `record_evaluation`) until it is `supported`;
3. `generate_for_account` opens those recommendations in the `--para` accounts' «Para ti»
   (the connections policy shows at most 10 pending at a time; more arrive as they decide);
4. with `--interesados`, the synthetic people have already pressed «Me interesa»
   (`decisions.decide`), so accepting creates the match (and the chat).

Nothing is inserted by hand beyond the synthetic people themselves (no pair, vote, opportunity or
match). The `--para` accounts are only read (strict preferences are never relaxed: whoever they
do not accept does not appear). Guards: refuses staging/production and any database that is not a
local `cupid*` one; writes only with `--yes`; never deletes an account that is not marked in
`dev_synthetic_accounts` for the dataset.
"""

import argparse
import asyncio
import re
import sys
import unicodedata
import uuid
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings
from cupid_api.core.db import set_local_timeouts
from cupid_api.devtools.connections.clean import clean_connections
from cupid_api.devtools.evaluations.clean import clean_evaluations
from cupid_api.devtools.matchmaking.clean import clean_dataset
from cupid_api.devtools.matchmaking.common import (
    BIOS,
    OCCUPATIONS,
    GuardError,
    Person,
    PhotoFactory,
    check_dataset,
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
from cupid_api.devtools.moderation.clean import clean_moderation
from cupid_api.modules.connections.application import decisions
from cupid_api.modules.connections.application.generation import generate_for_account
from cupid_api.modules.connections.bootstrap import build_context as build_connections
from cupid_api.modules.connections.domain.rules import Decision as ConnectionDecision
from cupid_api.modules.evaluations.application.record import record_evaluation
from cupid_api.modules.evaluations.bootstrap import build_context as build_evaluations
from cupid_api.modules.evaluations.domain.model import Decision
from cupid_api.modules.identity.application.facts import account_facts_many
from cupid_api.modules.matchmaking.application.assignment import (
    confirm_view,
    expire_assignments,
    top_up,
)
from cupid_api.modules.matchmaking.application.errors import AssignmentError
from cupid_api.modules.matchmaking.application.generation import (
    GENERATOR_LOCK,
    GenerationReport,
    run_generation,
    seed_one,
)
from cupid_api.modules.matchmaking.domain.exposure import period_start
from cupid_api.modules.profiles.application import matchmaking_facts as facts_api
from cupid_api.modules.profiles.application.service import account_state
from cupid_api.modules.profiles.domain.catalog import PROFILE_LIMITS
from cupid_api.modules.profiles.domain.rules import compute_completeness, compute_eligibility
from cupid_api.modules.safety.application.policy import safety_of_many
from cupid_api.modules.safety.domain.vocabulary import Capability

DATASET = "personas"
SEED = 1
MADRID = "28079"
MAX_COUNT = 200
MAX_ROUNDS = 80  # `top_up` calls per synthetic Cupid while looking for the pairs to back
# Pairs backed per owner's account. Each backed pair costs `min_evaluations` (5) assignments of
# the account's weekly exposure cap (150, `max_assignments_per_person_per_period`): 20 pairs plus
# the pairs seen without a vote stay well below it. «Para ti» shows at most 10 pending anyway.
BACK_LIMIT = 20
SEED_UNTIL = 15  # stop seeding an owner's account at this many pairs (`seed_one` adds up to 6)

# (first name, gender, demo photo identity). Women and men alternate; the photos are the
# authorized fictitious demo identities (only 10, so they repeat).
NAMES: tuple[tuple[str, str, str], ...] = (
    ("María", "woman", "lucia"), ("Javier", "man", "javier"), ("Elena", "woman", "nuria"),
    ("Pablo", "man", "hugo"), ("Laura", "woman", "irene"), ("Diego", "man", "diego"),
    ("Carmen", "woman", "sara"), ("Álvaro", "man", "alvaro"), ("Lucía", "woman", "rocio"),
    ("Marcos", "man", "marcos"), ("Paula", "woman", "lucia"), ("Sergio", "man", "javier"),
    ("Marta", "woman", "nuria"), ("Hugo", "man", "hugo"), ("Sara", "woman", "irene"),
    ("Daniel", "man", "diego"), ("Irene", "woman", "sara"), ("Adrián", "man", "alvaro"),
    ("Nuria", "woman", "rocio"), ("Raúl", "man", "marcos"),
)  # fmt: skip
INTERESTS = (
    ("running", "books", "hiking"), ("tapas", "series", "indie_film"), ("baking", "books", "running"),
    ("hiking", "series", "tapas"), ("indie_film", "running", "baking"),
)  # fmt: skip
PROMPTS = (
    ("sunday", "Un paseo largo y una cena improvisada."),
    ("sunday", "Mercadillo por la mañana y siesta sin culpa."),
    ("sunday", "Bici temprano y vermú con amigos."),
)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DOMAIN_RE = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$")


def slug(name: str) -> str:
    """`María` → `maria`, `Álvaro` → `alvaro` (e-mail local part)."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]", "", plain.lower())


def email_of(n: int, domain: str) -> str:
    name = NAMES[n % len(NAMES)][0]
    return f"{slug(name)}{n // len(NAMES) + 1}@{domain}"


@dataclass(frozen=True)
class Target:
    """One of the owner's test accounts (`--para`): only read, never written."""

    email: str
    account_id: uuid.UUID
    locality_id: str | None
    age_min: int | None  # strict preferences of the account (None: not a candidate)
    age_max: int | None
    candidate: bool
    blockers: tuple[str, ...] = ()  # why it is not a candidate (Spanish, for the console)


_REQUIREMENT_ES = {
    "first_name": "nombre", "birth_date": "fecha de nacimiento", "city": "ciudad",
    "gender": "género", "photo": "al menos una foto lista",
    "preference_genders": "géneros que buscas (preferencias)",
}  # fmt: skip


async def why_not_candidate(session: AsyncSession, account_id: uuid.UUID, today: date) -> list[str]:
    """The same rules the engine applies (`compute_eligibility` + safety), explained."""
    profiles = await facts_api.load_profiles(session, [account_id])
    profile = profiles.get(account_id)
    if profile is None:
        return ["no tiene perfil guardado (completa el asistente en la app)"]
    facts = (await account_facts_many(session, [account_id])).get(account_id)
    if facts is None:
        return ["la cuenta no está activa"]
    profile.basics.birth_date = facts.birth_date
    completeness = compute_completeness(profile, today)
    eligibility = compute_eligibility(profile, completeness, account_state(facts), today)
    out: list[str] = []
    if not eligibility.seeking_requested:
        out.append("«Busco pareja» está desactivado (Perfil → Ajustes del perfil)")
    # With «Busco pareja» off, `missing_required` lists only the Cupid requirements.
    if eligibility.seeking_requested and not eligibility.profile_complete:
        missing = [_REQUIREMENT_ES.get(r.value, r.value) for r in completeness.missing_required]
        out.append("falta en el perfil: " + (", ".join(missing) or "datos obligatorios"))
    if not eligibility.consent_granted:
        out.append("falta el consentimiento de datos sensibles (se da al activar «Busco pareja»)")
    if not eligibility.account_active:
        out.append("la cuenta no está activa")
    if not eligibility.age_confirmed:
        out.append("falta la declaración de mayoría de edad")
    if profile.preferences is None and eligibility.profile_complete:
        out.append("no tiene preferencias guardadas")
    state = (await safety_of_many(session, [account_id], datetime.now(UTC))).get(account_id)
    if state is not None and not state.allows(Capability.DISCOVER):
        out.append("tiene una medida de moderación o suspensión que la oculta")
    return out or ["no aparece como candidata (revisa el perfil en la app)"]


def age_window(targets: list[Target]) -> tuple[int, int]:
    """Ages every candidate target accepts (their limits are strict; never relaxed)."""
    lo, hi = 24, 42
    candidates = [t for t in targets if t.candidate and t.age_min and t.age_max]
    if candidates:
        lo = max(max(t.age_min or 18 for t in candidates), 18)
        hi = min(min(t.age_max or 99 for t in candidates), 60)
        if lo > hi:  # no common window: favour the first account
            first = candidates[0]
            lo, hi = max(first.age_min or 18, 18), min(first.age_max or 60, 60)
    return lo, hi


def build_person(n: int, today: date, *, domain: str, city: str, ages: tuple[int, int]) -> Person:
    name, gender, identity = NAMES[n % len(NAMES)]
    lo, hi = ages
    age = lo + (n * 7) % (hi - lo + 1)
    return Person(
        account_id=synthetic_id(DATASET, SEED, n),
        email=email_of(n, domain),
        first_name=name,
        birth_date=date(today.year - age, today.month, min(today.day, 28)),
        city=city,
        cupid=True,
        seeking=True,
        gender=gender,
        genders=(),
        any_gender=True,
        age_min=PROFILE_LIMITS.min_age,
        age_max=PROFILE_LIMITS.max_age,
        km=PROFILE_LIMITS.distance_max_km,
        interests=INTERESTS[n % len(INTERESTS)],
        lifestyle=("regular_exercise",),
        bio=f"{BIOS[n % len(BIOS)]} (Persona ficticia de prueba.)",
        occupation=OCCUPATIONS[n % len(OCCUPATIONS)],
        prompts=(PROMPTS[n % len(PROMPTS)],),
        photos=3,
        sensitive_consent=True,
        preferences=True,
        identity=identity,
    )


def parse_emails(raw: list[str]) -> list[str]:
    out: list[str] = []
    for item in raw:
        for part in re.split(r"[,\s]+", item.strip()):
            if not part:
                continue
            email = part.lower()
            if not EMAIL_RE.fullmatch(email):
                raise GuardError(f"--para: {part!r} no parece un correo.")
            if email not in out:
                out.append(email)
    return out


async def load_targets(session: AsyncSession, emails: list[str], today: date) -> list[Target]:
    """The owner's accounts by e-mail. Refuses unknown, deleted or synthetic accounts."""
    out: list[Target] = []
    for email in emails:
        row = (
            await session.execute(
                sa.text(
                    "SELECT a.id, p.locality_id, (d.account_id IS NOT NULL) AS synthetic "
                    "FROM accounts a LEFT JOIN profiles p ON p.account_id = a.id "
                    "LEFT JOIN dev_synthetic_accounts d ON d.account_id = a.id "
                    "WHERE lower(a.email) = :e AND a.deleted_at IS NULL"
                ),
                {"e": email},
            )
        ).first()
        if row is None:
            raise GuardError(f"--para: no existe la cuenta {email} (créala antes en la app).")
        if row.synthetic:
            raise GuardError(f"--para: {email} es una cuenta sintética, no una tuya.")
        facts = await facts_api.candidate_facts_many(session, [row.id], today)
        fact = facts.get(row.id)
        blockers = () if fact else tuple(await why_not_candidate(session, row.id, today))
        out.append(
            Target(
                email=email,
                account_id=row.id,
                locality_id=(fact.locality_id if fact else None) or row.locality_id,
                age_min=fact.age_min if fact else None,
                age_max=fact.age_max if fact else None,
                candidate=fact is not None,
                blockers=blockers,
            )
        )
    return out


@dataclass
class SetupResult:
    created: int = 0
    existing: int = 0
    pairs: int = 0
    backed: dict[str, int] = field(default_factory=dict)
    recommendations: dict[str, int] = field(default_factory=dict)
    interested: int = 0
    pool: int = 0  # new pairs among the synthetic people (Cupido)
    notes: list[str] = field(default_factory=list)


async def _dataset_ids(session: AsyncSession, dataset: str = DATASET) -> set[uuid.UUID]:
    rows = await session.execute(
        sa.text("SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d"), {"d": dataset}
    )
    return {r[0] for r in rows.all()}


async def create_people(
    settings: Settings,
    sm: async_sessionmaker[AsyncSession],
    count: int,
    password: str,
    *,
    domain: str,
    targets: list[Target],
    media_root: Path,
    result: SetupResult,
) -> list[uuid.UUID]:
    today = utcnow().date()
    city = next((t.locality_id for t in targets if t.locality_id), None) or MADRID
    people = [
        build_person(n, today, domain=domain, city=city, ages=age_window(targets))
        for n in range(count)
    ]
    async with sm() as session:
        have = await _dataset_ids(session)
        todo = [p for p in people if p.account_id not in have]
        taken = (
            await session.execute(
                sa.text("SELECT lower(email) FROM accounts WHERE lower(email) = ANY(:e)"),
                {"e": [p.email for p in todo]},
            )
        ).scalars()
        clash = sorted(taken)
        await session.rollback()
    if clash:
        raise GuardError(
            "Ya existen cuentas con estos correos (no son de `personas`): "
            + ", ".join(clash)
            + ". Bórralas o usa otro --domain."
        )
    result.existing = len(have)
    if todo:
        async with sm() as session:
            await insert_people(
                session, todo, dataset=DATASET, seed=SEED,
                password_hash=await hash_password(settings, password), photos="files",
                factory=PhotoFactory(media_root), now=utcnow(), rng_seed=f"{DATASET}-{len(have)}",
            )  # fmt: skip
            await session.commit()
    result.created = len(todo)
    async with sm() as session:
        ids = sorted(await _dataset_ids(session))
        await session.rollback()
    return ids


async def index_all(
    sm: async_sessionmaker[AsyncSession], settings: Settings, ids: list[uuid.UUID]
) -> None:
    await index_people(sm, make_context(settings), ids, utcnow(), concurrency=1)


async def seed_targets(
    sm: async_sessionmaker[AsyncSession], settings: Settings, targets: list[Target]
) -> int:
    """Pairs seeded ONLY from the owner's accounts (owner ↔ synthetic), under the generator lock,
    with the engine's own `seed_one`: nothing else exists yet for the voters to be offered."""
    ctx = make_context(settings)
    report = GenerationReport()
    for _attempt in range(30):
        async with sm() as guard:
            # Intentionally idle while the other sessions work (A-02).
            await set_local_timeouts(guard, idle_in_transaction_ms=0)
            got = await guard.scalar(
                sa.text("SELECT pg_try_advisory_xact_lock(:a, :b)"),
                {"a": GENERATOR_LOCK[0], "b": GENERATOR_LOCK[1]},
            )
            if not got:  # the API's periodic generator is running: wait for it
                await guard.rollback()
                await asyncio.sleep(1)
                continue
            for _pass in range(10):
                before = report.pairs_created + report.pairs_reactivated
                for t in targets:
                    async with sm() as session:
                        if len(await _target_pairs(session, t.account_id)) >= SEED_UNTIL:
                            await session.rollback()
                            continue
                        await seed_one(session, ctx, ctx.config, t.account_id, utcnow(), report)
                        await session.commit()
                if report.pairs_created + report.pairs_reactivated == before:
                    break
            await guard.rollback()
            break
    return report.pairs_created + report.pairs_reactivated


async def run_engine(sm: async_sessionmaker[AsyncSession], settings: Settings) -> int:
    """The normal generation: the pairs among the synthetic people (the Cupido pool)."""
    ctx = make_context(settings)
    created = 0
    for _ in range(20):
        report = await run_generation(sm, ctx, utcnow(), max_seeds=400, reconcile=False)
        created += report.pairs_created + report.pairs_reactivated
        if report.ran and report.pairs_created + report.pairs_reactivated == 0:
            break
        if not report.ran:
            await asyncio.sleep(1)
    return created


async def _target_pairs(session: AsyncSession, target: uuid.UUID) -> dict[uuid.UUID, str]:
    """Active pairs of an owner's account with a person of the dataset → support state."""
    rows = await session.execute(
        sa.text(
            "SELECT mp.id, coalesce(c.support_state, 'pending') FROM matchmaking_pairs mp "
            "LEFT JOIN evaluation_pair_cycles c ON c.pair_id = mp.id AND c.cycle = mp.evaluation_cycle "
            "WHERE mp.status = 'active' AND (mp.account_low = :t OR mp.account_high = :t) "
            "AND (CASE WHEN mp.account_low = :t THEN mp.account_high ELSE mp.account_low END) IN "
            "(SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d)"
        ),
        {"t": target, "d": DATASET},
    )
    return {r[0]: r[1] for r in rows.all()}


async def back_target_pairs(
    settings: Settings,
    sm: async_sessionmaker[AsyncSession],
    targets: list[Target],
    voters: list[uuid.UUID],
    result: SetupResult,
) -> None:
    """The synthetic people (as Cupids) vote `fit` on the owner's pairs until `supported`.

    They vote ONLY on those pairs: any other pair they are offered (e.g. created meanwhile by the
    API's periodic generator) is left unvoted and simply expires, so the pairs among the synthetic
    people reach the owner's Cupido tab untouched."""
    mm = make_context(settings)
    # Engine parameter, not a bypass: without on-demand generation `top_up` only offers pairs
    # that already exist (the owner's), instead of filling the voters' slots with new ones.
    mm.config = replace(mm.config, on_demand_seeds=0)
    ev = build_evaluations(settings, mm)
    wanted: set[uuid.UUID] = set()
    async with sm() as session:
        for t in targets:
            states = await _target_pairs(session, t.account_id)
            room = BACK_LIMIT - sum(1 for st in states.values() if st == "supported")
            open_ = sorted(
                p for p, st in states.items() if st not in ("supported", "not_supported")
            )
            wanted |= set(open_[: max(0, room)])
        await session.rollback()
    if not wanted:
        return
    for voter in voters:
        for _round in range(MAX_ROUNDS):
            async with sm() as session:
                open_rows = await session.execute(
                    sa.text(
                        "SELECT mp.id FROM matchmaking_pairs mp LEFT JOIN evaluation_pair_cycles c "
                        "ON c.pair_id = mp.id AND c.cycle = mp.evaluation_cycle WHERE mp.id = ANY(:ids) "
                        "AND mp.status = 'active' AND coalesce(c.support_state, 'pending') "
                        "NOT IN ('supported', 'not_supported')"
                    ),
                    {"ids": list(wanted)},
                )
                pending = {r[0] for r in open_rows.all()}
                await session.rollback()
            if not pending:
                break
            async with sm() as session:
                got = await top_up(sm, session, mm, voter, 3, utcnow())
            if not got.items:
                break
            mine = [item for item in got.items if item.pair.id in pending]
            others = [item for item in got.items if item.pair.id not in pending]
            for item in mine:
                pair_id = item.pair.id
                op = uuid.uuid5(uuid.NAMESPACE_URL, f"cupii-dev:{DATASET}:vote:{voter}:{pair_id}")
                try:
                    async with sm() as session:
                        await record_evaluation(
                            session, ev, voter, item.assignment.id, Decision.FIT, op, utcnow()
                        )
                except AssignmentError as exc:
                    result.notes.append(f"voto rechazado: {exc.code.value}")
            if others:
                # A Cupid never holds two open pairs that share a person, so a pair it does not
                # vote on (e.g. between two of the owner's accounts) would block it. It is seen
                # and left without a vote (the real flow), then expires at its own `expires_at`.
                for item in others:
                    async with sm() as session:
                        await confirm_view(session, mm, voter, item.assignment.id, utcnow())
                async with sm() as session:
                    await expire_assignments(
                        session, mm, max(i.assignment.expires_at for i in others), cupid_id=voter
                    )
                    await session.commit()
            elif not mine:
                break
    async with sm() as session:
        for t in targets:
            states = await _target_pairs(session, t.account_id)
            result.backed[t.email] = sum(1 for s in states.values() if s == "supported")
            result.pairs += len(states)
        await session.rollback()


async def open_recommendations(
    settings: Settings,
    sm: async_sessionmaker[AsyncSession],
    targets: list[Target],
    *,
    interested: bool,
    result: SetupResult,
) -> None:
    ctx = build_connections(settings, make_context(settings))
    for t in targets:
        async with sm() as session:
            await generate_for_account(session, ctx, t.account_id, utcnow())
        async with sm() as session:
            rows = (
                await session.execute(
                    sa.text(
                        "SELECT other.id, other.account_id FROM connection_participants me "
                        "JOIN connection_opportunities o ON o.id = me.opportunity_id AND o.status = 'open' "
                        "JOIN connection_participants other ON other.opportunity_id = o.id AND other.account_id <> me.account_id "
                        "JOIN dev_synthetic_accounts d ON d.account_id = other.account_id AND d.dataset = :d "
                        "WHERE me.account_id = :t AND me.state = 'pending'"
                    ),
                    {"t": t.account_id, "d": DATASET},
                )
            ).all()
            await session.rollback()
        result.recommendations[t.email] = len(rows)
        if not interested:
            continue
        for rec_id, person_id in rows:
            op = uuid.uuid5(uuid.NAMESPACE_URL, f"cupii-dev:{DATASET}:interested:{rec_id}")
            try:
                async with sm() as session:
                    receipt = await decisions.decide(
                        session, ctx, person_id, rec_id, ConnectionDecision.INTERESTED, op, utcnow()
                    )
                if not receipt.replayed:
                    result.interested += 1
            except Exception as exc:
                result.notes.append(f"«Me interesa» no registrado: {type(exc).__name__}")


async def setup(
    settings: Settings,
    count: int,
    password: str,
    *,
    emails: list[str],
    domain: str,
    interested: bool,
    media_root: Path,
) -> SetupResult:
    result = SetupResult()
    async with open_db(settings) as (_e, sm):
        async with sm() as session:
            targets = await load_targets(session, parse_emails(emails), utcnow().date())
            await session.rollback()
        blocked = [t for t in targets if not t.candidate]
        if blocked:
            # Creating people now would be useless for these accounts (no pairs, wrong ages):
            # say exactly what is missing and stop before writing anything.
            raise GuardError(
                "estas cuentas aún no son candidatas, así que nadie les aparecería:\n"
                + "\n".join(f"  · {t.email}: " + "; ".join(t.blockers) for t in blocked)
                + "\nCorrígelo en la app y vuelve a ejecutar (o quítalas de PARA)."
            )
        ids = await create_people(
            settings, sm, count, password, domain=domain, targets=targets,
            media_root=media_root, result=result,
        )  # fmt: skip
        await index_all(sm, settings, [*ids, *(t.account_id for t in targets)])
        candidates = [t for t in targets if t.candidate]
        if candidates:
            # Order matters: back the owner's pairs while they are the only pairs, then create
            # the pool among the synthetic people (no vote ever touches it).
            await seed_targets(sm, settings, candidates)
            await back_target_pairs(settings, sm, candidates, ids, result)
            await open_recommendations(
                settings, sm, candidates, interested=interested, result=result
            )
        result.pool = await run_engine(sm, settings)
    return result


# ------------------------------------------------------------------------------------ show
async def show(settings: Settings, emails: list[str], domain_hint: str | None = None) -> None:
    async with open_db(settings) as (_e, sm), sm() as session:
        rows = (
            await session.execute(
                sa.text(
                    "SELECT a.email, p.first_name, p.gender, a.birth_date FROM dev_synthetic_accounts d "
                    "JOIN accounts a ON a.id = d.account_id JOIN profiles p ON p.account_id = a.id "
                    "WHERE d.dataset = :d ORDER BY a.created_at, a.email"
                ),
                {"d": DATASET},
            )
        ).all()
        targets = await load_targets(session, emails, utcnow().date()) if emails else []
        summary: list[tuple[str, int, int, int]] = []
        for t in targets:
            states = await _target_pairs(session, t.account_id)
            open_recs = int(
                await session.scalar(
                    sa.text(
                        "SELECT count(*) FROM connection_participants me JOIN connection_opportunities o "
                        "ON o.id = me.opportunity_id AND o.status = 'open' WHERE me.account_id = :t"
                    ),
                    {"t": t.account_id},
                )
                or 0
            )
            summary.append(
                (t.email, len(states), sum(s == "supported" for s in states.values()), open_recs)
            )
        pool = int(
            await session.scalar(
                sa.text(
                    "SELECT count(*) FROM matchmaking_pairs mp "
                    "JOIN dev_synthetic_accounts a ON a.account_id = mp.account_low AND a.dataset = :d "
                    "JOIN dev_synthetic_accounts b ON b.account_id = mp.account_high AND b.dataset = :d "
                    "LEFT JOIN evaluation_pair_cycles c ON c.pair_id = mp.id AND c.cycle = mp.evaluation_cycle "
                    "WHERE mp.status = 'active' AND mp.recommendation_lock IS NULL "
                    "AND coalesce(c.support_state, 'pending') NOT IN ('supported', 'not_supported')"
                ),
                {"d": DATASET},
            )
            or 0
        )
        await session.rollback()
    today = utcnow().date()
    print(
        f"\nPersonas de prueba (dataset {DATASET!r}): {len(rows)}. Contraseña: SYNTHETIC_PASSWORD."
    )
    print(f"  {'Correo':<28} {'Nombre':<9} {'Género':<7} Edad")
    for email, name, gender, birth in rows:
        age = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
        print(f"  {email:<28} {name or '-':<9} {gender or '-':<7} {age}")
    print(
        f"\nCupido: {pool} parejas entre estas personas pendientes de evaluar (para cualquier Cupido)."
    )
    for email, pairs, backed, recs in summary:
        print(
            f"{email}: {pairs} parejas con estas personas, {backed} respaldadas por la comunidad, "
            f"{recs} recomendaciones abiertas en «Para ti»."
        )
    for t in targets:
        if not t.candidate:
            print(
                f"  ⚠ {t.email} NO es candidata, por eso no le sale nadie: " + "; ".join(t.blockers)
            )
    if any(t.candidate for t in targets) and summary and all(p == 0 for _e, p, _b, _r in summary):
        print(
            "  Tus cuentas ya son candidatas pero aún no tienen parejas con estas personas: vuelve "
            "a ejecutar `make personas` con el mismo PARA (no duplica a nadie)."
        )


# ----------------------------------------------------------------------------- cleaning
async def release_exposure(
    sm: async_sessionmaker[AsyncSession], settings: Settings, dataset: str, *, apply: bool
) -> dict[str, int]:
    """Give back to the accounts OUTSIDE the dataset the exposure that the dataset's Cupids used
    (`matchmaking_exposure` is a counter: the assignments vanish in the cascade, the count would
    stay and the weekly cap would block the owner's accounts after a few runs). Same rule as the
    engine: an assignment holds a plaza unless it expired/was invalidated without being viewed;
    a viewed one also counts as a view. Never below zero; the cap itself is untouched."""
    days = make_context(settings).config.exposure_period_days
    async with sm() as session:
        rows = (
            await session.execute(
                sa.text(
                    "SELECT m.member, x.assigned_at, x.status, x.viewed_at IS NOT NULL "
                    "FROM matchmaking_assignments x JOIN matchmaking_pairs mp ON mp.id = x.pair_id "
                    "CROSS JOIN LATERAL (VALUES (mp.account_low), (mp.account_high)) AS m(member) "
                    "WHERE x.cupid_account_id IN (SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d) "
                    "AND m.member NOT IN (SELECT account_id FROM dev_synthetic_accounts WHERE dataset = :d)"
                ),
                {"d": dataset},
            )
        ).all()
        give: dict[tuple[uuid.UUID, date], list[int]] = {}
        for member, assigned_at, status, viewed in rows:
            slot = give.setdefault((member, period_start(assigned_at, days)), [0, 0])
            if viewed or status not in ("expired", "invalidated"):
                slot[0] += 1
            if viewed:
                slot[1] += 1
        if apply:
            for (member, start), (assigned, views) in sorted(give.items()):
                await session.execute(
                    sa.text(
                        "UPDATE matchmaking_exposure SET assigned = GREATEST(0, assigned - :a), "
                        "viewed = GREATEST(0, viewed - :v) WHERE account_id = :m AND period_start = :p"
                    ),
                    {"a": assigned, "v": views, "m": member, "p": start},
                )
            await session.commit()
        else:
            await session.rollback()
    return {
        "accounts": len({m for m, _ in give}),
        "assignments": sum(a for a, _ in give.values()),
    }


async def remove_dataset(
    settings: Settings, dataset: str, media_root: Path, *, apply: bool
) -> dict[str, Any]:
    """Everything of a synthetic dataset, in order: its connections, its votes, its synthetic
    reports and finally its accounts (the rest cascades). Accounts outside the dataset are never
    deleted; their own reports stay (moderation evidence, Phase 8)."""
    out: dict[str, Any] = {}
    async with open_db(settings) as (_e, sm):
        out["connections"] = await clean_connections(sm, dataset, apply=apply)
        out["votes"] = await clean_evaluations(settings, sm, dataset, apply=apply)
        out["syntheticReports"] = await clean_moderation(sm, apply=apply)
        out["exposureReturned"] = await release_exposure(sm, settings, dataset, apply=apply)
        out["accounts"] = await clean_dataset(sm, dataset, media_root, apply=apply)
    return out


# ------------------------------------------------------------------------------------- CLI
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.people")
    p.add_argument("--database-url", default=None)
    p.add_argument("--media-root", type=Path, default=None)
    sub = p.add_subparsers(dest="command", required=True)
    sp = sub.add_parser("setup", help="crea o amplía las personas de prueba")
    sp.add_argument("--count", type=int, default=20)
    sp.add_argument("--para", action="append", default=[], help="tus cuentas de prueba (correos)")
    sp.add_argument("--domain", default="example.com")
    sp.add_argument("--interesados", action="store_true", help="ya han pulsado «Me interesa»")
    sp.add_argument("--yes", action="store_true", help="obligatorio para escribir")
    sh = sub.add_parser("show")
    sh.add_argument("--para", action="append", default=[])
    cl = sub.add_parser("clean", help=f"borra el dataset {DATASET!r}")
    cl.add_argument("--yes", action="store_true")
    pd = sub.add_parser("purge-dataset", help="borra otro dataset sintético (p. ej. escenario)")
    pd.add_argument("dataset")
    pd.add_argument("--yes", action="store_true")
    return p.parse_args(argv)


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings(args.database_url)
    print(f"Base de datos de destino: {check_target(settings)}")
    media_root = args.media_root or settings.media_root
    if args.command == "show":
        await show(settings, parse_emails(args.para))
        return 0
    if args.command in ("clean", "purge-dataset"):
        dataset = DATASET if args.command == "clean" else check_dataset(args.dataset)
        removed = await remove_dataset(settings, dataset, media_root, apply=args.yes)
        verb = "Borrado" if args.yes else "SIMULACRO (sin CONFIRM=yes no se borra nada); borraría"
        print(f"{verb} del dataset {dataset!r}: {removed}")
        return 0
    count = args.count
    if not 1 <= count <= MAX_COUNT:
        raise GuardError(f"--count debe estar entre 1 y {MAX_COUNT}.")
    domain = args.domain.lower()
    if not DOMAIN_RE.fullmatch(domain):
        raise GuardError(f"--domain no válido: {args.domain!r}.")
    emails = parse_emails(args.para)
    print(
        f"Plan: {count} personas (dataset {DATASET!r}, {email_of(0, domain)}, {email_of(1, domain)}…) "
        f"para {', '.join(emails) or '(ninguna cuenta tuya)'}{' · ya interesadas' if args.interesados else ''}"
    )
    if not args.yes:
        print("Falta --yes: no se ha hecho nada.")
        return 2
    password, generated = synthetic_password()
    result = await setup(
        settings, count, password, emails=emails, domain=domain,
        interested=args.interesados, media_root=media_root,
    )  # fmt: skip
    print(
        f"Creadas: {result.created} (ya existían {result.existing}). "
        f"Parejas con tus cuentas: {result.pairs}; respaldadas: {result.backed}; "
        f"recomendaciones pendientes en «Para ti»: {result.recommendations}; "
        f"parejas nuevas entre ellas (Cupido): {result.pool}"
        + (f"; ya interesadas: {result.interested}" if args.interesados else "")
    )
    for note in dict.fromkeys(result.notes):
        print(f"  Nota: {note}")
    await show(settings, emails)
    print(
        f"\nContraseña de las cuentas nuevas (se muestra una vez): {password}"
        if generated and result.created
        else "\nContraseña: la de SYNTHETIC_PASSWORD."
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    try:
        return asyncio.run(_run(parse_args(argv)))
    except GuardError as exc:  # the message is already on stderr
        return int(exc.code or 2)


if __name__ == "__main__":
    sys.exit(main())
