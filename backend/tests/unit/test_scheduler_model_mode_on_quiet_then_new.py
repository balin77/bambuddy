"""Mode on, a quiet retell of a side ask then a new kind is told."""

import pytest

from backend.tests.unit.test_scheduler_model_farm_day_simulation import Farm, _add_item, _mode, ctx  # noqa: F401


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48", "onNL"])
async def test_mode_on_quiet_side_ask_then_new_kind(ctx, mode):
    await _mode(ctx, on=mode != "off", hours={"off": None, "on48": "48", "onNL": ""}[mode])
    f = Farm(ctx)
    f.job = await _add_item(ctx)
    f.on = {1, 2, 3}
    f.unmatched = {1}
    f.idle = {1, 2}
    await f.plates_set(2, 0)
    await f.pass_(2)
    await f.plates_set(2, 3)
    f.idle = {1}
    await f.pass_(2)
    await f.plates_set(2, 0)
    f.idle = {1, 2}
    await f.pass_(2)
    f.on = {1, 2}
    await f.pass_(2)
    told = [r for _, _, t in f.log for r in t]
    assert any("Plate changer empty" in r for r in told), f.dump()
    assert any("Offline" in r for r in told), f.dump()
    storms, lost = f.analyse(ignore_filament_lost=True)
    assert not storms, f.dump()
