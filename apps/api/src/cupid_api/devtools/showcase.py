# ruff: noqa: E501  (dev tool: long SQL lines, CLI output)
"""Ten complete demo users with real activity (DEVELOPMENT ONLY, dataset `completa`).

    python -m cupid_api.devtools.showcase setup --yes     # idempotent
    python -m cupid_api.devtools.showcase show
    python -m cupid_api.devtools.showcase clean [--yes]   # dry-run without --yes

Ten fictitious adults (30-43) with readable addresses (`nuriafull@example.com`, …), the SAME
development password (`DEMO_PASSWORD`, Argon2id with the product's hasher) and complete profiles
(bio, occupation, interests of `interests-2`, strict preferences, the authorized demo photos
through the real photo pipeline). Accounts, consents and profile rows are written like the other
synthetic tools (`insert_people`, marked in `dev_synthetic_accounts`); EVERYTHING else goes
through the product services, in this order:

1. the engine creates every compatible pair (`seed_one`) and the candidate index (`refresh_candidate`);
2. the ten, as Cupids, vote through real assignments (`top_up` → `confirm_view` → `record_evaluation`);
   a pair they must not vote on is left to expire WITHOUT being viewed, so it stays available;
3. supported pairs become recommendations (`generate_for_account`); people decide
   (`decisions.decide`); a match is born only from two «Me interesa» (`_create_match`);
4. chats through `send_message`/`mark_read`; feedback through `put_feedback`;
5. the declined recommendations close by the real expiry (`expire_due`); reputation, badges,
   rewards and ranking are COMPUTED by the reputation pipeline (`run_once`), never written.

Times: the activity is replayed on a simulated clock in the past (declined recommendations 17
days ago so that they have expired today; matches and chats over the last 6 days). Every service
receives that instant as its `now`, exactly as it receives the real one.

Idempotent: deterministic ids for operations, votes and messages (replays), and each step first
checks what already exists. The plan (who votes what, who decides what) is fixed below and was
checked against the reputation rules (`rep-1`): no anti-abuse anomaly, five Cupids eligible for
the ranking. Guards: refuses staging/production and any non-local or non-`cupid*` database.
"""

import argparse
import asyncio
import sys
import uuid
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

import sqlalchemy as sa
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from cupid_api.core.config import Settings
from cupid_api.core.db import set_local_timeouts
from cupid_api.devtools.matchmaking.common import (
    GuardError,
    Person,
    PhotoFactory,
    check_target,
    demo_photos,
    hash_password,
    index_people,
    insert_people,
    load_settings,
    make_context,
    open_db,
    synthetic_id,
    utcnow,
)
from cupid_api.modules.chat.application import messages as chat_messages
from cupid_api.modules.chat.application import reading as chat_reading
from cupid_api.modules.chat.application.context import ChatContext
from cupid_api.modules.connections.application import decisions
from cupid_api.modules.connections.application.expiry import expire_due
from cupid_api.modules.connections.application.generation import (
    CREATED,
    generate_one,
    plan_batch,
)
from cupid_api.modules.connections.bootstrap import build_context as build_connections
from cupid_api.modules.connections.domain.rules import Decision as ConnectionDecision
from cupid_api.modules.evaluations.application.record import record_evaluation
from cupid_api.modules.evaluations.application.support_queries import supported_pairs_of
from cupid_api.modules.evaluations.bootstrap import build_context as build_evaluations
from cupid_api.modules.evaluations.domain.model import Decision
from cupid_api.modules.matchmaking.application.assignment import (
    confirm_view,
    expire_assignments,
    top_up,
)
from cupid_api.modules.matchmaking.application.errors import AssignmentError
from cupid_api.modules.matchmaking.application.generation import (
    GENERATOR_LOCK,
    GenerationReport,
    seed_one,
)
from cupid_api.modules.reputation.application import processing as rep_processing
from cupid_api.modules.reputation.application import rewards_service
from cupid_api.modules.reputation.application import service as rep_service
from cupid_api.modules.reputation.bootstrap import build_context as build_reputation
from cupid_api.modules.reputation.domain.vocabulary import Feedback

DATASET = "completa"
SEED = 1
MADRID = "28079"
DOMAIN = "example.com"
# Development-only password of the ten demo accounts (asked for by the owner, documented in
# docs/TEST_ACCOUNTS.md). Never valid outside development/test: the guards refuse other targets.
DEMO_PASSWORD = "123456ivan"  # noqa: S105
ACCOUNT_AGE_DAYS = (
    45  # the accounts «joined» this long ago (no new-account signal on the first vote)
)
PHASE_DECLINED_DAYS = 17  # declined recommendations: created 17 days ago, expired by now (TTL 14)
PHASE_RECENT_DAYS = 6  # matches, open recommendations and chats: the last 6 days
MAX_ROUNDS = 60


# ------------------------------------------------------------------------------------ people
@dataclass(frozen=True)
class Demo:
    key: str
    email: str
    first_name: str
    gender: str
    age: int
    identity: str  # authorized demo photo identity (apps/mobile/assets/demo-photos)
    occupation: str
    bio: str
    interests: tuple[str, ...]
    genders: tuple[str, ...]
    any_gender: bool
    age_min: int
    age_max: int
    km: int


_W, _M = ("woman",), ("man",)
PEOPLE: tuple[Demo, ...] = (
    Demo("nuria", "nuriafull@example.com", "Nuria", "woman", 31, "nuria",
         "Bióloga en un laboratorio de aguas",
         "Analizo agua entre semana y los sábados busco la que sale de alguna fuente de la sierra. "
         "Me apunto a una ruta, a un concierto pequeño o a una sobremesa larga. Me gusta la gente "
         "que pregunta y escucha la respuesta.",
         ("nature", "music", "food", "travel"), _M, False, 29, 45, 30),
    Demo("laura", "laurafull@example.com", "Laura", "woman", 32, "irene",
         "Fisioterapeuta deportiva",
         "Entre semana arreglo espaldas; los domingos patino por Madrid Río hasta que me olvido "
         "del móvil. Me río con facilidad, cocino regular y organizo viajes con demasiadas "
         "pestañas abiertas. Valoro que alguien cumpla lo que dice.",
         ("sport", "travel", "plans", "film_series"), _M, False, 30, 45, 25),
    Demo("marta", "marta.full@example.com", "Marta", "woman", 37, "sara",
         "Ceramista y profesora de torno",
         "Tengo un taller pequeño en Lavapiés donde doy clases de torno: me encanta la cara de "
         "quien saca su primer cuenco. Fuera del barro, exposiciones, novela negra y mercados de "
         "sábado. Me quedo con el humor, la calma y la curiosidad.",
         ("art_culture", "reading", "plans", "food"), (), True, 30, 48, 20),
    Demo("elena", "elenafull@example.com", "Elena", "woman", 33, "lucia",
         "Fotógrafa",
         "Fotografío bodas para pagarme los viajes en los que fotografío todo lo demás. Siempre "
         "llevo una cámara y un plan B por si llueve. Me gustan las cenas sin reloj, el cine en "
         "versión original y las conversaciones que se alargan.",
         ("travel", "art_culture", "film_series", "food", "nature"), _M, False, 30, 45, 40),
    Demo("sofia", "sofiafull@example.com", "Sofía", "woman", 30, "rocio",
         "Ingeniera de software",
         "Programo aplicaciones de transporte público, así que sé qué autobús llega tarde antes "
         "que nadie. Desconecto con ciencia ficción, yoga y conciertos en los que acabo bailando. "
         "Busco complicidad y a alguien que no se lo tome todo tan en serio.",
         ("technology", "reading", "music", "sport"), ("man", "woman"), False, 28, 44, 30),
    Demo("juan", "juanfull@example.com", "Juan", "man", 34, "hugo",
         "Enfermero de urgencias",
         "Enfermero de urgencias con turnos imposibles y un golden, Lupo, que decide la mitad de "
         "mis planes. Pádel los martes, arroces los domingos y bares de barrio siempre que puedo. "
         "Me apetece conocer a alguien sin prisa y con ganas de reír.",
         ("sport", "food", "nature", "plans"), _W, False, 28, 44, 30),
    Demo("carlos", "carlosfull@example.com", "Carlos", "man", 43, "javier",
         "Profesor de historia en un instituto",
         "Doy historia en un instituto y aún disfruto cuando alguien pregunta «¿y eso por qué?». "
         "Me gustan los paseos largos, los libros de viajes y las tertulias con vino. Divorciado, "
         "sin dramas y con ganas de compartir planes tranquilos.",
         ("reading", "art_culture", "travel", "food"), _W, False, 30, 46, 30),
    Demo("pablo", "pablofull@example.com", "Pablo", "man", 36, "marcos",
         "Cocinero en un restaurante de barrio",
         "Cocino en un restaurante de barrio en Chamberí y en mis días libres sigo cocinando, "
         "pero para amigos y con música. Me pierden los mercados, el cine de autor y las ciudades "
         "nuevas. Busco a alguien con quien compartir mesa y sobremesa.",
         ("food", "film_series", "music", "travel", "plans"), (), True, 29, 45, 30),
    Demo("david", "davidfull@example.com", "David", "man", 35, "diego",
         "Arquitecto técnico",
         "Paso la semana entre obras y planos y el fin de semana entre montañas. Hago pan de masa "
         "madre con resultados variables y escalo lo justo para presumir. Me gusta la gente "
         "directa, con planes y con ganas de improvisar alguno.",
         ("nature", "sport", "food", "technology"), _W, False, 29, 42, 30),
    Demo("alvaro", "alvarofull@example.com", "Álvaro", "man", 30, "alvaro",
         "Ingeniero de energías renovables",
         "Diseño instalaciones solares y salgo en bici siempre que el trabajo me deja. Planes al "
         "aire libre, documentales y una cerveza después de una buena ruta. Sociable, puntual "
         "hasta la exageración y con ganas de conocer a alguien de verdad.",
         ("sport", "nature", "technology", "film_series"), ("man", "woman"), False, 28, 45, 50),
)  # fmt: skip
BY_KEY = {p.key: p for p in PEOPLE}
LABEL = " (Perfil ficticio de prueba.)"

# ------------------------------------------------------------------------------------ plan
# Each pair is (a, b) by key. Voters are the Cupids whose `fit` makes the pair `supported`
# (exactly 5 = `min_evaluations`). Decisions: «I» interested, «D» «Descartar», «-» pending.
Pair = tuple[str, str]
DECLINED: dict[Pair, tuple[str, str, str]] = {
    ("nuria", "juan"): ("alvaro sofia pablo carlos elena", "I", "D"),
    ("nuria", "pablo"): ("david alvaro elena carlos marta", "D", "D"),
    ("laura", "carlos"): ("pablo alvaro marta elena nuria", "D", "I"),
    ("laura", "david"): ("carlos pablo alvaro elena nuria", "I", "D"),
    ("laura", "alvaro"): ("marta carlos nuria pablo elena", "D", "D"),
    ("elena", "juan"): ("nuria pablo carlos alvaro david", "D", "I"),
    ("sofia", "pablo"): ("nuria carlos alvaro elena laura", "I", "D"),
    ("sofia", "alvaro"): ("elena nuria pablo carlos marta", "D", "I"),
}
MATCHES: dict[Pair, str] = {
    ("laura", "juan"): "alvaro elena pablo carlos nuria",
    ("sofia", "david"): "alvaro carlos pablo elena nuria",
    ("marta", "david"): "carlos elena alvaro pablo nuria",
    ("marta", "juan"): "elena pablo carlos alvaro nuria",
}
OPEN: dict[Pair, tuple[str, str, str]] = {
    ("nuria", "alvaro"): ("laura marta pablo sofia carlos", "-", "I"),
    ("marta", "carlos"): ("juan nuria pablo laura sofia", "-", "-"),
    ("marta", "alvaro"): ("sofia elena pablo david nuria", "I", "-"),
    ("elena", "pablo"): ("alvaro juan sofia carlos marta", "-", "-"),
}
# Evaluations in progress (below the support threshold, so they stay in Cupido).
IN_PROGRESS: dict[Pair, tuple[tuple[str, Decision], ...]] = {
    ("nuria", "carlos"): (("laura", Decision.FIT), ("juan", Decision.FIT)),
    ("laura", "pablo"): (("marta", Decision.FIT), ("sofia", Decision.NO_FIT)),
    ("marta", "sofia"): (("elena", Decision.FIT),),
    ("elena", "alvaro"): (("sofia", Decision.FIT), ("juan", Decision.NO_FIT)),
}
# Match timeline (days before now) and conversations: (sender key, hours after the match, text).
MATCH_DAYS: dict[Pair, float] = {
    ("laura", "juan"): 5.0, ("sofia", "david"): 4.0, ("marta", "david"): 3.0, ("marta", "juan"): 0.4,
}  # fmt: skip
CHATS: dict[Pair, tuple[tuple[str, float, str], ...]] = {
    ("laura", "juan"): (
        (
            "juan",
            0.5,
            "¡Hola, Laura! Me ha hecho gracia lo de las pestañas abiertas para organizar viajes. ¿Cuál es el último que tienes a medio planear?",
        ),
        (
            "laura",
            2.0,
            "Hola, Juan 😊 Ahora mismo, Asturias en primavera. Tengo una lista de rutas que no cabe en un fin de semana, así que toca elegir. ¿Tú eres más de playa o de monte?",
        ),
        (
            "juan",
            3.5,
            "De monte, sin duda, y Lupo todavía más. Aunque con mis turnos, a veces el plan es el parque del Oeste a las ocho de la mañana.",
        ),
        (
            "laura",
            20.0,
            "Pues a esa hora patino yo por Madrid Río, así que no somos tan distintos. ¿Qué tal la guardia de ayer?",
        ),
        (
            "juan",
            22.0,
            "Larga, pero tranquila para lo que suele ser. Ahora mismo solo pienso en un arroz y en dormir doce horas.",
        ),
        (
            "laura",
            23.0,
            "Lo del arroz me interesa más que lo de dormir. ¿Es verdad que los haces los domingos?",
        ),
        (
            "juan",
            26.0,
            "Verdad verdadera. El de verduras me sale bien; el negro, depende del día. Prometo no presumir más hasta que lo pruebes.",
        ),
        (
            "laura",
            48.0,
            "Trato hecho. Mientras tanto, ¿te apetece un café esta semana? Conozco uno cerca de Príncipe Pío con terraza.",
        ),
        (
            "juan",
            49.0,
            "Me apetece mucho. Libro el jueves por la tarde, ¿te va bien sobre las seis?",
        ),
        (
            "laura",
            50.0,
            "Jueves a las seis, perfecto. Si llueve, el plan B es el mismo café pero dentro 😄",
        ),
        (
            "juan",
            96.0,
            "Ya tengo el jueves marcado. Por cierto, Lupo se ha enterado y quiere venir, pero le he dicho que la primera cita es solo para humanos.",
        ),
        (
            "laura",
            98.0,
            "Dile que la segunda puede ser en el parque y que me la apunto. ¡Hasta el jueves!",
        ),
    ),
    ("sofia", "david"): (
        (
            "sofia",
            1.0,
            "Hola, David. Tengo que preguntarlo: ¿cuántos intentos de masa madre van ya?",
        ),
        (
            "david",
            3.0,
            "Hola, Sofía 😄 Once. El último por fin subió, aunque quedó un poco plano por arriba. ¿Tú cocinas?",
        ),
        (
            "sofia",
            5.0,
            "Lo justo para sobrevivir. Lo mío es más el yoga y perderme en conciertos. ¿Qué música te gusta?",
        ),
        (
            "david",
            26.0,
            "Un poco de todo: indie, algo de jazz cuando trabajo y rock cuando conduzco hacia la sierra. ¿Algún concierto pronto?",
        ),
        (
            "sofia",
            30.0,
            "Hay uno en la Sala Clamores dentro de dos semanas que tiene buena pinta. Aún estoy decidiendo si ir.",
        ),
        (
            "david",
            76.0,
            "Si te animas, me encantaría acompañarte. Y si sale mal el concierto, al menos hablamos de pan.",
        ),
    ),
    ("marta", "david"): (
        (
            "marta",
            4.0,
            "Hola, David. Lo de escalar «lo justo para presumir» me ha hecho reír. ¿Dónde sueles ir?",
        ),
    ),
    ("marta", "juan"): (
        (
            "juan",
            1.0,
            "Hola, Marta. ¿Es verdad que en tu taller la gente sale con su primer cuenco? Siempre he querido probar el torno.",
        ),
        (
            "marta",
            3.0,
            "¡Hola, Juan! Verdad, aunque el primero suele salir más cenicero que cuenco 😄 ¿Te atreverías a una clase de prueba?",
        ),
        ("juan", 6.0, "Me atrevo si después me dejas invitarte a un vermú por Lavapiés."),
    ),
}
# Who has read the conversation up to the end (the rest leave the last messages unread).
READ_ALL: dict[Pair, tuple[str, ...]] = {
    ("laura", "juan"): ("laura", "juan"),
    ("sofia", "david"): ("david",),
    ("marta", "david"): ("marta",),
    ("marta", "juan"): ("juan",),
}
FEEDBACK: tuple[tuple[Pair, str], ...] = (
    (("laura", "juan"), "laura"), (("laura", "juan"), "juan"), (("sofia", "david"), "sofia"),
)  # fmt: skip
RANKING_OPT_IN = ("nuria", "elena", "carlos", "pablo", "alvaro", "laura", "marta")
SPOTLIGHT_OPT_IN = ("nuria", "elena", "carlos")


def _voters(spec: str) -> list[str]:
    return spec.split()


def account_of(key: str) -> uuid.UUID:
    return synthetic_id(DATASET, SEED, [p.key for p in PEOPLE].index(key))


def _key_of(account_id: uuid.UUID) -> str:
    for p in PEOPLE:
        if account_of(p.key) == account_id:
            return p.key
    raise KeyError(account_id)


def _op(*parts: object) -> uuid.UUID:
    return uuid.uuid5(uuid.NAMESPACE_URL, "cupii-dev:" + DATASET + ":" + ":".join(map(str, parts)))


def _birth(age: int, today: date) -> date:
    """A birth date that gives exactly `age` today (also before this year's birthday: from
    1 January to the birthday the old formula gave one year less and broke the plan)."""
    month, day = 3 + (age % 9), 10 + (age % 15)
    year = today.year - age - (1 if (today.month, today.day) < (month, day) else 0)
    return date(year, month, day)


# -------------------------------------------------------------------------- simulated clock
@dataclass
class Clock:
    """Monotonic simulated instant handed to the services as `now`."""

    at: datetime

    def tick(self, seconds: float = 45) -> datetime:
        self.at += timedelta(seconds=seconds)
        return self.at

    def at_least(self, instant: datetime) -> datetime:
        if instant > self.at:
            self.at = instant
        return self.at


@dataclass
class Report:
    created: int = 0
    pairs: int = 0
    votes: int = 0
    opportunities: int = 0
    decisions: int = 0
    matches: int = 0
    messages: int = 0
    expired: int = 0
    notes: list[str] = field(default_factory=list)


# ------------------------------------------------------------------------------- steps
def _person(d: Demo, today: date, photos: int) -> Person:
    return Person(
        account_id=account_of(d.key), email=d.email, first_name=d.first_name,
        birth_date=_birth(d.age, today), city=MADRID, cupid=True, seeking=True, gender=d.gender,
        genders=d.genders, any_gender=d.any_gender, age_min=d.age_min, age_max=d.age_max,
        km=d.km, interests=d.interests, bio=d.bio + LABEL, occupation=d.occupation,
        photos=photos, sensitive_consent=True, preferences=True, identity=d.identity,
    )  # fmt: skip


async def create_accounts(
    settings: Settings, sm: async_sessionmaker[AsyncSession], media_root: Path, report: Report
) -> None:
    now = utcnow()
    catalog = demo_photos()
    missing = [p.identity for p in PEOPLE if p.identity not in catalog]
    if missing:
        raise GuardError(f"faltan fotos de demo autorizadas para: {', '.join(missing)}.")
    for d in PEOPLE:
        if len(d.bio + LABEL) > 300 or len(d.occupation) > 50 or len(d.interests) > 5:
            raise GuardError(f"perfil de {d.first_name} fuera de los límites del producto.")
    async with sm() as session:
        rows = (
            await session.execute(
                sa.text(
                    "SELECT lower(a.email), d.dataset FROM accounts a LEFT JOIN dev_synthetic_accounts d "
                    "ON d.account_id = a.id WHERE lower(a.email) = ANY(:e) OR a.id = ANY(:i)"
                ),
                {"e": [p.email for p in PEOPLE], "i": [account_of(p.key) for p in PEOPLE]},
            )
        ).all()
        await session.rollback()
    foreign = sorted(e or "?" for e, ds in rows if ds != DATASET)
    if foreign:
        raise GuardError(
            "ya existen cuentas con estos correos que no son de esta demo: "
            + ", ".join(foreign)
            + ". Bórralas antes (no se tocan cuentas ajenas)."
        )
    have = {e for e, _ in rows}
    todo = [_person(d, now.date(), len(catalog[d.identity])) for d in PEOPLE if d.email not in have]
    if not todo:
        return
    async with sm() as session:
        await insert_people(
            session, todo, dataset=DATASET, seed=SEED,
            password_hash=await hash_password(settings, settings.test_accounts_password()),
            photos="files",
            factory=PhotoFactory(media_root), now=now, rng_seed=DATASET,
        )  # fmt: skip
        await backdate(
            session, [p.account_id for p in todo], now - timedelta(days=ACCOUNT_AGE_DAYS)
        )
        await session.commit()
    report.created = len(todo)


async def mark_test_accounts(sm: async_sessionmaker[AsyncSession]) -> None:
    """Phase 14 (ADR 0032): the ten people are controlled test accounts (own cohort, no mail)."""
    async with sm() as session:
        await session.execute(
            sa.text("UPDATE accounts SET is_test_account = true WHERE id = ANY(:i)"),
            {"i": [account_of(p.key) for p in PEOPLE]},
        )
        await session.commit()


# Rows written by `insert_people` for a new account, and their instants: the demo people joined
# `ACCOUNT_AGE_DAYS` ago, so the replayed activity never happens before their account, consents
# or photos existed (the services compare these instants with the `now` they receive).
_BACKDATE = {
    "accounts": ("id", ("created_at", "updated_at", "email_verified_at", "age_declared_at")),
    "consent_records": ("account_id", ("created_at", "recorded_at", "accepted_at")),
    "profiles": ("account_id", ("created_at", "updated_at")),
    "profile_photos": ("account_id", ("created_at", "updated_at", "ready_at")),
    "search_preferences": ("account_id", ("created_at", "updated_at")),
}


async def backdate(session: AsyncSession, ids: list[uuid.UUID], joined: datetime) -> None:
    for table, (key, wanted) in _BACKDATE.items():
        present = set(
            (
                await session.scalars(
                    sa.text(
                        "SELECT column_name FROM information_schema.columns "
                        "WHERE table_schema = current_schema() AND table_name = :t"
                    ),
                    {"t": table},
                )
            ).all()
        )
        cols = [c for c in wanted if c in present]
        if cols:
            sets = ", ".join(f"{c} = :j" for c in cols)
            await session.execute(
                sa.text(f"UPDATE {table} SET {sets} WHERE {key} = ANY(:i)"),  # noqa: S608
                {"j": joined, "i": ids},
            )


async def ensure_pairs(
    settings: Settings, sm: async_sessionmaker[AsyncSession], at: datetime, report: Report
) -> dict[Pair, uuid.UUID]:
    """Index the ten and let the engine seed their compatible pairs (under the generator lock)."""
    ctx = make_context(settings)
    ids = [account_of(p.key) for p in PEOPLE]
    await index_people(sm, ctx, ids, at, concurrency=1)
    planned = {*DECLINED, *MATCHES, *OPEN, *IN_PROGRESS}
    pairs = await load_pairs(sm)
    if planned - set(pairs):
        gen = GenerationReport()
        for _attempt in range(60):
            async with sm() as guard:
                await set_local_timeouts(guard, idle_in_transaction_ms=0)
                got = await guard.scalar(
                    sa.text("SELECT pg_try_advisory_xact_lock(:a, :b)"),
                    {"a": GENERATOR_LOCK[0], "b": GENERATOR_LOCK[1]},
                )
                if not got:
                    await guard.rollback()
                    await asyncio.sleep(1)
                    continue
                for _pass in range(12):
                    before = gen.pairs_created + gen.pairs_reactivated
                    for account_id in ids:
                        async with sm() as session:
                            await seed_one(session, ctx, ctx.config, account_id, at, gen)
                            await session.commit()
                    if gen.pairs_created + gen.pairs_reactivated == before:
                        break
                await guard.rollback()
                break
        pairs = await load_pairs(sm)
    absent = sorted(planned - set(pairs))
    if absent:
        raise GuardError(
            "el motor no ha creado estas parejas del plan (¿preferencias cambiadas?): "
            + ", ".join(f"{a}-{b}" for a, b in absent)
        )
    report.pairs = len(pairs) // 2
    return pairs


async def load_pairs(sm: async_sessionmaker[AsyncSession]) -> dict[Pair, uuid.UUID]:
    ids = {account_of(p.key): p.key for p in PEOPLE}
    async with sm() as session:
        rows = (
            await session.execute(
                sa.text(
                    "SELECT id, account_low, account_high FROM matchmaking_pairs "
                    "WHERE account_low = ANY(:i) AND account_high = ANY(:i)"
                ),
                {"i": list(ids)},
            )
        ).all()
        await session.rollback()
    out: dict[Pair, uuid.UUID] = {}
    for pid, low, high in rows:
        a, b = ids[low], ids[high]
        out[(a, b)] = pid
        out[(b, a)] = pid
    return out


async def _voted(sm: async_sessionmaker[AsyncSession], cupid: uuid.UUID) -> set[uuid.UUID]:
    async with sm() as session:
        rows = await session.scalars(
            sa.text("SELECT pair_id FROM evaluations WHERE cupid_account_id = :c"), {"c": cupid}
        )
        out = set(rows.all())
        await session.rollback()
    return out


async def vote_phase(
    settings: Settings,
    sm: async_sessionmaker[AsyncSession],
    clock: Clock,
    pairs: dict[Pair, uuid.UUID],
    wanted: dict[str, dict[uuid.UUID, Decision]],
    report: Report,
) -> None:
    """Each Cupid votes ONLY its planned pairs, through real assignments, taking turns (one
    `top_up` each per round): the planned pairs gather votes for everybody at once, and the
    engine offers pairs in progress first, so fewer pairs are skipped and more stay unseen for
    the app. A pair a Cupid is offered and must not vote is seen and left (the real flow)."""
    mm = make_context(settings)
    mm.config = replace(mm.config, on_demand_seeds=0)  # only the pairs that exist
    ev = build_evaluations(settings, mm)
    todo: dict[str, dict[uuid.UUID, Decision]] = {}
    for key, plan in wanted.items():
        left = dict(plan)
        for pid in await _voted(sm, account_of(key)):
            left.pop(pid, None)
        if left:
            todo[key] = left
    stuck: set[str] = set()
    for _round in range(MAX_ROUNDS):
        active = [k for k, left in todo.items() if left and k not in stuck]
        if not active:
            break
        for key in active:
            if not await _vote_turn(sm, mm, ev, clock, key, todo[key], report):
                stuck.add(key)
    for key, left in todo.items():
        for pid in left:
            names = [f"{a}-{b}" for (a, b), p in pairs.items() if p == pid and a < b]
            report.notes.append(f"{key} no pudo votar {names[0] if names else pid}")


async def _vote_turn(
    sm: async_sessionmaker[AsyncSession],
    mm: Any,
    ev: Any,
    clock: Clock,
    key: str,
    todo: dict[uuid.UUID, Decision],
    report: Report,
) -> bool:
    """One `top_up` of one Cupid. Returns False when the engine has nothing more to offer."""
    cupid = account_of(key)
    async with sm() as session:
        got = await top_up(sm, session, mm, cupid, 3, clock.tick())
    if not got.items:
        return False
    planned = set(todo)
    mine = [i for i in got.items if i.pair.id in planned]
    for item in mine:
        async with sm() as session:
            await confirm_view(session, mm, cupid, item.assignment.id, clock.tick(5))
            await session.commit()
        try:
            async with sm() as session:
                receipt = await record_evaluation(
                    session, ev, cupid, item.assignment.id, todo[item.pair.id],
                    _op("vote", key, item.pair.id), clock.tick(40),
                )  # fmt: skip
            if not receipt.replayed:
                report.votes += 1
        except AssignmentError as exc:
            report.notes.append(f"voto de {key} rechazado: {exc.code.value}")
        todo.pop(item.pair.id, None)
    others = [i for i in got.items if i.pair.id not in planned]
    if others and todo:
        # Seen and left without a vote, then it expires at its own time. Only while planned
        # votes remain, so the Cupid keeps as many unseen pairs as possible for the app.
        for item in others:
            async with sm() as session:
                await confirm_view(session, mm, cupid, item.assignment.id, clock.tick(8))
                await session.commit()
        until = max(i.assignment.expires_at for i in others)
        async with sm() as session:
            await expire_assignments(session, mm, until, cupid_id=cupid)
            await session.commit()
        clock.at_least(until + timedelta(seconds=1))
    elif others:
        # Done: give the pairs back unseen (they stay available in the app).
        until = max(i.assignment.expires_at for i in others)
        async with sm() as session:
            await expire_assignments(session, mm, until, cupid_id=cupid)
            await session.commit()
        clock.at_least(until + timedelta(seconds=1))
    return bool(mine) or bool(others)


async def _participation(
    sm: async_sessionmaker[AsyncSession], pair_id: uuid.UUID, key: str
) -> tuple[uuid.UUID, str, uuid.UUID] | None:
    """(participation id, its state, opportunity id) of `key` in the pair's latest opportunity."""
    async with sm() as session:
        row = (
            await session.execute(
                sa.text(
                    "SELECT cp.id, cp.state, o.id FROM connection_opportunities o "
                    "JOIN connection_participants cp ON cp.opportunity_id = o.id AND cp.account_id = :a "
                    "JOIN matchmaking_pairs mp ON mp.account_low = o.account_low AND mp.account_high = o.account_high "
                    "WHERE mp.id = :p ORDER BY o.created_at DESC LIMIT 1"
                ),
                {"a": account_of(key), "p": pair_id},
            )
        ).first()
        await session.rollback()
    return (row[0], row[1], row[2]) if row else None


async def decide(
    settings: Settings,
    sm: async_sessionmaker[AsyncSession],
    pairs: dict[Pair, uuid.UUID],
    pair: Pair,
    key: str,
    choice: str,
    at: datetime,
    report: Report,
) -> uuid.UUID | None:
    """Record a planned decision (idempotent). Returns the match id when one exists."""
    if choice == "-":
        return None
    part = await _participation(sm, pairs[pair], key)
    if part is None:
        report.notes.append(f"{pair[0]}-{pair[1]}: no hay recomendación para {key}")
        return None
    rec_id, _state, _opp = part
    ctx = build_connections(settings, make_context(settings))
    decision = ConnectionDecision.INTERESTED if choice == "I" else ConnectionDecision.DECLINED
    async with sm() as session:
        result = await decisions.decide(
            session, ctx, account_of(key), rec_id, decision, _op("decide", rec_id), at
        )
    if not result.replayed:
        report.decisions += 1
    return result.match_id


async def match_of(sm: async_sessionmaker[AsyncSession], pair: Pair) -> uuid.UUID | None:
    a, b = sorted((account_of(pair[0]), account_of(pair[1])))
    async with sm() as session:
        found = await session.scalar(
            sa.text("SELECT id FROM matches WHERE account_low = :a AND account_high = :b"),
            {"a": a, "b": b},
        )
        await session.rollback()
    return found if isinstance(found, uuid.UUID) else None


async def chat(
    settings: Settings,
    sm: async_sessionmaker[AsyncSession],
    pair: Pair,
    match_id: uuid.UUID,
    start: datetime,
    report: Report,
) -> None:
    ctx = ChatContext(
        settings=settings, connections=build_connections(settings, make_context(settings))
    )
    last_seq: int | None = None
    for n, (sender, hours, body) in enumerate(CHATS.get(pair, ())):
        at = start + timedelta(hours=hours)
        if at >= utcnow():
            at = utcnow() - timedelta(minutes=5 * (len(CHATS[pair]) - n))
        async with sm() as session:
            result = await chat_messages.send_message(
                session, ctx, account_of(sender), match_id, _op("msg", pair, n), body, at
            )
        last_seq = result.message.seq
        if not result.replayed:
            report.messages += 1
    if last_seq is None:
        return
    for key in READ_ALL.get(pair, ()):
        async with sm() as session:
            await chat_reading.mark_read(
                session, ctx, account_of(key), match_id, last_seq, utcnow() - timedelta(minutes=1)
            )


async def recommend(
    settings: Settings,
    sm: async_sessionmaker[AsyncSession],
    pairs: dict[Pair, uuid.UUID],
    pair: Pair,
    at: datetime,
    report: Report,
) -> None:
    """Create the recommendation of ONE supported pair at `at` (the connections generator's own
    `plan_batch` + `generate_one`, with every check it applies)."""
    if await _participation(sm, pairs[pair], pair[0]) is not None:
        return  # already recommended (idempotent)
    ctx = build_connections(settings, make_context(settings))
    async with sm() as session:
        supported = [
            p
            for p in await supported_pairs_of(session, account_of(pair[0]), limit=200)
            if p.pair_id == pairs[pair]
        ]
        ready, skipped = await plan_batch(session, ctx, supported, at)
        outcome = await generate_one(session, ctx, ready[0], at) if ready else None
        if outcome == CREATED:
            await session.commit()
            report.opportunities += 1
        else:
            await session.rollback()
            why = outcome or ", ".join(skipped) or "no respaldada"
            report.notes.append(f"{pair[0]}-{pair[1]}: recomendación no creada ({why})")


async def setup(settings: Settings, media_root: Path) -> Report:
    report = Report()
    real_now = utcnow()

    def ago(days: float, hours: float = 0) -> datetime:
        return real_now - timedelta(days=days, hours=hours)

    async with open_db(settings) as (_e, sm):
        await create_accounts(settings, sm, media_root, report)
        await mark_test_accounts(sm)
        clock = Clock(ago(PHASE_DECLINED_DAYS + 1, 6))
        pairs = await ensure_pairs(settings, sm, clock.tick(), report)

        # 1. Every planned vote, through real assignments (about 18 days ago).
        votes: dict[str, dict[uuid.UUID, Decision]] = {}
        for pair, spec in [
            *((p, v[0]) for p, v in DECLINED.items()),
            *MATCHES.items(),
            *((p, v[0]) for p, v in OPEN.items()),
        ]:
            for voter in _voters(spec):
                votes.setdefault(voter, {})[pairs[pair]] = Decision.FIT
        for pair, partial in IN_PROGRESS.items():
            for voter, choice in partial:
                votes.setdefault(voter, {})[pairs[pair]] = choice
        await vote_phase(settings, sm, clock, pairs, votes, report)

        # 2. Recommendations nobody completed: 17 days ago, decided the next day (TTL 14 days,
        #    so they have expired by now and close as `declined` with the real expiry below).
        for n, pair in enumerate(DECLINED):
            await recommend(settings, sm, pairs, pair, ago(PHASE_DECLINED_DAYS, -n * 0.5), report)
        for n, (pair, (_v, first, second)) in enumerate(DECLINED.items()):
            base = ago(PHASE_DECLINED_DAYS - 1, -n)
            await decide(settings, sm, pairs, pair, pair[0], first, base, report)
            await decide(
                settings, sm, pairs, pair, pair[1], second, base + timedelta(hours=3), report
            )

        # 3. Matches: recommended a day before both said «Me interesa»; then they talk.
        for pair, days in sorted(MATCH_DAYS.items(), key=lambda kv: -kv[1]):
            await recommend(settings, sm, pairs, pair, ago(days + 1), report)
            await decide(settings, sm, pairs, pair, pair[1], "I", ago(days, 2), report)
            match_id = await decide(settings, sm, pairs, pair, pair[0], "I", ago(days), report)
            match_id = match_id or await match_of(sm, pair)
            if match_id is None:
                report.notes.append(f"{pair[0]}-{pair[1]}: no se creó el match")
                continue
            await chat(settings, sm, pair, match_id, ago(days), report)

        # 4. Open recommendations in «Para ti» (3 days ago; one side may already be interested).
        for n, (pair, (_v, first, second)) in enumerate(OPEN.items()):
            await recommend(settings, sm, pairs, pair, ago(3, -n), report)
            await decide(settings, sm, pairs, pair, pair[0], first, ago(2, -n), report)
            await decide(settings, sm, pairs, pair, pair[1], second, ago(2, -n - 0.5), report)

        # 5. The present: real expiry of what is due, feedback, then the reputation pipeline.
        now = utcnow()
        conn = build_connections(settings, make_context(settings))
        async with sm() as session:
            report.expired = await expire_due(session, conn, now)
            await session.commit()
        async with sm() as session:
            await expire_assignments(session, make_context(settings), now)
            await session.commit()
        rep = build_reputation(settings)
        for pair, key in FEEDBACK:
            match_id = await match_of(sm, pair)
            if match_id is not None:
                async with sm() as session:
                    await rep_service.put_feedback(
                        session, rep, account_of(key), match_id, Feedback.POSITIVE, now
                    )
        await rep_processing.run_once(sm, rep, now)
        for key in RANKING_OPT_IN:
            async with sm() as session:
                await rep_service.set_participation(session, rep, account_of(key), True, now)
        for key in SPOTLIGHT_OPT_IN:
            async with sm() as session:
                await rewards_service.set_spotlight_participation(
                    session, rep, account_of(key), True, now
                )
        await rep_processing.run_once(sm, rep, utcnow())
        await rep_processing.refresh_ranking(sm, rep, utcnow(), force=True)
        await rep_processing.refresh_spotlight(sm, rep, utcnow(), force=True)
        async with sm() as session:
            report.matches = int(
                await session.scalar(
                    sa.text(
                        "SELECT count(*) FROM matches WHERE account_low = ANY(:i) AND account_high = ANY(:i)"
                    ),
                    {"i": [account_of(p.key) for p in PEOPLE]},
                )
                or 0
            )
            await session.rollback()
    return report


# ------------------------------------------------------------------------------------ show
LEVEL_ES = {
    1: "Nuevo", 2: "En prácticas", 3: "Destacado", 4: "Experto", 5: "De confianza", 6: "Referente",
}  # fmt: skip


async def collect(settings: Settings) -> dict[str, Any]:
    ids = [account_of(p.key) for p in PEOPLE]
    async with open_db(settings) as (_e, sm), sm() as session:

        async def q(sql: str) -> Any:
            return await session.execute(sa.text(sql), {"i": ids})

        profiles = {
            r[0]: r for r in (await q(
                "SELECT a.id, a.email, p.first_name, a.birth_date, p.is_cupid, p.is_seeking, "
                "(SELECT count(*) FROM profile_photos f WHERE f.account_id = a.id AND f.status = 'ready'), "
                "(SELECT count(*) FROM profile_interests i WHERE i.account_id = a.id), "
                "(c.account_id IS NOT NULL) AS candidate "
                "FROM accounts a JOIN profiles p ON p.account_id = a.id "
                "LEFT JOIN matchmaking_candidates c ON c.account_id = a.id WHERE a.id = ANY(:i)"
            )).all()
        }  # fmt: skip
        reputation = {
            r[0]: r for r in (await q(
                "SELECT r.account_id, r.level, r.recommendations, r.resolved, r.connections, "
                "r.ranking_opt_in, e.position, "
                "(SELECT count(*) FROM reputation_badges b WHERE b.account_id = r.account_id AND b.revoked_at IS NULL), "
                "(SELECT count(*) FROM reputation_rewards g WHERE g.account_id = r.account_id AND g.revoked_at IS NULL) "
                "FROM cupid_reputation r LEFT JOIN reputation_ranking_entries e ON e.account_id = r.account_id AND e.run_id = (SELECT max(id) FROM reputation_ranking_runs) "
                "WHERE r.account_id = ANY(:i)"
            )).all()
        }  # fmt: skip
        matches = (await q(
            "SELECT m.account_low, m.account_high, m.status, m.created_at, "
            "(SELECT count(*) FROM chat_messages x WHERE x.conversation_id = m.id) "
            "FROM matches m WHERE m.account_low = ANY(:i) AND m.account_high = ANY(:i) ORDER BY m.created_at"
        )).all()  # fmt: skip
        opps = (await q(
            "SELECT o.account_low, o.account_high, o.status, o.close_reason, "
            "array_agg(cp.account_id || ':' || cp.state) FROM connection_opportunities o "
            "JOIN connection_participants cp ON cp.opportunity_id = o.id "
            "WHERE o.account_low = ANY(:i) AND o.account_high = ANY(:i) "
            "GROUP BY o.id ORDER BY o.created_at"
        )).all()  # fmt: skip
        pending_pairs = int((await q(
            "SELECT count(*) FROM matchmaking_pairs WHERE account_low = ANY(:i) AND account_high = ANY(:i) "
            "AND status = 'active' AND evaluation_open AND recommendation_lock IS NULL"
        )).scalar() or 0)  # fmt: skip
        votes = int(
            (await q("SELECT count(*) FROM evaluations WHERE cupid_account_id = ANY(:i)")).scalar()
            or 0
        )
        # Pairs each Cupid can still be offered in Cupido: open for it now, or never seen in the
        # pair's current cycle (the same rule as the engine's selection).
        available = {
            r[0]: int(r[1])
            for r in (await q(
                "SELECT c.id, count(mp.id) FROM accounts c JOIN matchmaking_pairs mp ON mp.status = 'active' "
                "AND mp.evaluation_open AND mp.recommendation_lock IS NULL AND c.id NOT IN (mp.account_low, mp.account_high) "
                "AND mp.account_low = ANY(:i) AND mp.account_high = ANY(:i) "
                "WHERE c.id = ANY(:i) AND NOT EXISTS (SELECT 1 FROM matchmaking_assignments x WHERE x.pair_id = mp.id "
                "AND x.cupid_account_id = c.id AND x.evaluation_cycle = mp.evaluation_cycle "
                "AND x.status <> 'assigned' AND NOT (x.status IN ('expired', 'invalidated') AND x.viewed_at IS NULL)) "
                "GROUP BY c.id"
            )).all()
        }  # fmt: skip
        await session.rollback()
    return {
        "profiles": profiles, "reputation": reputation, "matches": matches, "opps": opps,
        "pending_pairs": pending_pairs, "votes": votes, "available": available,
    }  # fmt: skip


async def show(settings: Settings) -> None:
    data = await collect(settings)
    today = utcnow().date()
    name = {account_of(p.key): BY_KEY[p.key].first_name for p in PEOPLE}
    print(
        f"\nCuentas de prueba controladas (dataset {DATASET!r}). "
        "Contraseña: la de TEST_ACCOUNT_PASSWORD o la compartida de desarrollo."
    )
    print(
        f"  {'Correo':<26} {'Nombre':<7} Edad Fotos Int. Cand. {'Nivel':<12} Rec Res Ac Ranking Ins Rec. Cupido"
    )
    for p in PEOPLE:
        aid = account_of(p.key)
        pr = data["profiles"].get(aid)
        if pr is None:
            print(f"  {p.email:<26} (no creada; ejecuta `make cuentas-prueba`)")
            continue
        birth = pr[3]
        age = today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))
        rp = data["reputation"].get(aid)
        level = LEVEL_ES.get(rp[1], rp[1]) if rp else "-"
        pos = (str(rp[6]) if rp and rp[6] else ("aún no" if rp and rp[5] else "no")) if rp else "-"
        print(
            f"  {p.email:<26} {pr[2]:<7} {age:>4} {pr[6]:>5} {pr[7]:>4} {'sí' if pr[8] else 'no':>5} "
            f"{level:<12} {rp[2] if rp else 0:>3} {rp[3] if rp else 0:>3} {rp[4] if rp else 0:>2} "
            f"{pos:>7} {rp[7] if rp else 0:>3} {rp[8] if rp else 0:>4} {data['available'].get(aid, 0):>6}"
        )
    print("\nMatches (conversación):")
    for low, high, status, created, msgs in data["matches"]:
        print(f"  {name[low]} ↔ {name[high]}: {status}, {created:%d/%m %H:%M} UTC, {msgs} mensajes")
    print("\nRecomendaciones (Para ti):")
    state_es = {"pending": "pendiente", "interested": "le interesa", "declined": "descartó"}
    for low, high, status, reason, parts in data["opps"]:
        who = ", ".join(
            f"{name[uuid.UUID(x.split(':')[0])]} {state_es.get(x.split(':')[1], x.split(':')[1])}"
            for x in parts
        )
        label = status if status != "closed" else f"cerrada ({reason})"
        print(f"  {name[low]} - {name[high]}: {label}; {who}")
    print(
        f"\nCupido: {data['pending_pairs']} parejas entre estas cuentas esperan evaluaciones; "
        f"{data['votes']} votos registrados."
    )


async def remove(settings: Settings, media_root: Path, *, apply: bool) -> dict[str, Any]:
    from cupid_api.devtools.people import remove_dataset

    return await remove_dataset(settings, DATASET, media_root, apply=apply)


# ------------------------------------------------------------------------------------- CLI
def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(prog="cupid_api.devtools.showcase")
    p.add_argument("--database-url", default=None)
    p.add_argument("--media-root", type=Path, default=None)
    sub = p.add_subparsers(dest="command", required=True)
    sp = sub.add_parser("setup")
    sp.add_argument("--yes", action="store_true", help="obligatorio para escribir")
    sub.add_parser("show")
    cl = sub.add_parser("clean")
    cl.add_argument("--yes", action="store_true")
    return p.parse_args(argv)


async def _run(args: argparse.Namespace) -> int:
    settings = load_settings(args.database_url)
    target = check_target(settings)
    media_root = args.media_root or settings.media_root
    print(f"BD destino: {target}")
    if args.command == "show":
        await show(settings)
        return 0
    if args.command == "clean":
        out = await remove(settings, media_root, apply=args.yes)
        print(("Borrado: " if args.yes else "Simulacro (añade --yes): ") + str(out))
        return 0
    if not args.yes:
        raise GuardError("setup escribe en la BD: añade --yes.")
    report = await setup(settings, media_root)
    print(
        f"Cuentas nuevas: {report.created}; parejas: {report.pairs}; votos nuevos: {report.votes}; "
        f"recomendaciones nuevas: {report.opportunities}; decisiones nuevas: {report.decisions}; "
        f"mensajes nuevos: {report.messages}; caducadas ahora: {report.expired}; matches: {report.matches}."
    )
    for note in report.notes:
        print(f"  ⚠ {note}")
    await show(settings)
    return 1 if report.notes else 0


def main(argv: list[str] | None = None) -> int:
    return asyncio.run(_run(parse_args(argv)))


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["DATASET", "DEMO_PASSWORD", "PEOPLE", "account_of", "collect", "setup", "show"]
_ = UTC
