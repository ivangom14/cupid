"""Synthetic tooling: cleaning touches only `synthetic` rows; the seed degrades safely."""

from cupid_api.devtools.moderation.clean import clean_moderation
from cupid_api.devtools.moderation.seed import seed_reports
from tests.moderation.conftest import World, make_case, sql


async def test_clean_is_a_simulation_unless_applied_and_spares_real_rows(world: World) -> None:
    await make_case(world, tag="real")  # real (not synthetic) case and report
    synth = await make_case(world, "spam", tag="synth")
    await sql(
        world, "UPDATE moderation_reports SET synthetic = true WHERE case_id = :c", c=synth.id
    )
    await sql(world, "UPDATE moderation_cases SET synthetic = true WHERE id = :c", c=synth.id)
    sm = world.h.app.state.sessionmaker

    dry = await clean_moderation(sm, apply=False)
    assert dry["reports"] == 1 and dry["cases"] == 1 and dry["realReportsKept"] == 1
    assert (await sql(world, "SELECT count(*) FROM moderation_cases"))[0][0] == 2  # nothing written

    done = await clean_moderation(sm, apply=True)
    assert done["deleted"]["reports"] == 1 and done["deleted"]["cases"] == 1
    assert (await sql(world, "SELECT count(*) FROM moderation_cases"))[0][0] == 1
    assert (await sql(world, "SELECT count(*) FROM moderation_reports WHERE NOT synthetic"))[0][
        0
    ] == 1


async def test_seed_without_recommendations_reports_it_and_writes_nothing(world: World) -> None:
    ctx = world.h.app.state.moderation
    out = await seed_reports(
        world.h.app.state.sessionmaker, ctx, "escenario", ["A", "B"], apply=True
    )
    assert out["filed"] == 0 and out["skipped"]
