"""A compatible pair with distinctive (fictitious) data, plus direct drivers of the service."""

import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

from cupid_api.core.llm import FakeGenerator
from cupid_api.modules.matchmaking.application.quips import QuipResult, get_or_generate
from cupid_api.modules.matchmaking.infrastructure.models import PairModel
from cupid_api.modules.profiles.application.matchmaking_facts import public_views_many
from tests.matchmaking.helpers import MADRID, ApiUser, Bed

TEXT = "Esta pareja promete una ruta por el monte y un buen debate sobre dónde merendar."
OTHER_TEXT = "Aquí alguien traerá el mapa y alguien traerá galletas, y las galletas ganarán."
BIO_A = "Los domingos madrugo para subir montañas con mi termo."
BIO_B = "Colecciono vinilos y cocino arroces los viernes."


@dataclass
class Pair:
    a: uuid.UUID
    b: uuid.UUID
    id: uuid.UUID


async def make_people(bed: Bed, suffix: str = "", **common: Any) -> Pair:
    a = await bed.person(
        f"Zuleyka{suffix}",
        born=date(1992, 3, 10),
        bio=BIO_A,
        interests=("nature", "travel"),
        city=MADRID,
        **common,
    )
    b = await bed.person(
        f"Baltasar{suffix}",
        gender="man",
        genders=("woman",),
        born=date(1991, 5, 2),
        bio=BIO_B,
        interests=("music", "nature"),
        **common,
    )
    return Pair(a, b, await bed.make_pair(a, b))


def use(bed: Bed, *script: Any, **kwargs: Any) -> FakeGenerator:
    fake = FakeGenerator(script, **{"default": TEXT, **kwargs})
    bed.ctx.generator = fake
    return fake


async def ask(bed: Bed, pair: Pair) -> QuipResult:
    """`get_or_generate` as the route calls it (live public profiles, injectable clock)."""
    async with bed.sm() as s:
        model = await s.get(PairModel, pair.id)
        assert model is not None
        profiles = await public_views_many(s, {pair.a, pair.b}, bed.now.date())
    return await get_or_generate(bed.sm, bed.ctx, model, profiles, bed.now)


async def quip_rows(bed: Bed) -> list[Any]:
    return await bed.sql("SELECT * FROM matchmaking_pair_quips ORDER BY created_at")


async def cupid_with_item(bed: Bed, email: str = "cupido@example.com") -> tuple[ApiUser, str]:
    bed.config(on_demand_seeds=0)
    cupid = await bed.api_user(email)
    items = (await cupid.request(1)).json()["items"]
    assert len(items) == 1
    return cupid, items[0]["id"]
