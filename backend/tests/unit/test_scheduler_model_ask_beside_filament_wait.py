"""A new request that joins a model job's standing filament wait.

All day X1C-1 stands idle without the job's colour (nobody loads it), X1C-2 and
X1C-3 print other jobs. At 10:00 X1C-2's plate changer runs empty; at 11:00
X1C-3 drops off. Each is a new request of a kind the job was never told of.
"""

import pytest

from backend.tests.unit.test_scheduler_model_farm_day_simulation import Farm, _add_item, _mode, ctx  # noqa: F401


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48", "onNL"])
async def test_new_kind_beside_standing_filament_wait_is_told(ctx, mode):
    await _mode(ctx, on=mode != "off", hours={"off": None, "on48": "48", "onNL": ""}[mode])
    f = Farm(ctx)
    f.job = await _add_item(ctx)  # Any X1C
    f.on = {1, 2, 3}
    f.unmatched = {1}
    f.idle = {1}
    await f.pass_(6)
    f.skip(3600)
    await f.plates_set(2, 0)
    f.idle = {1, 2}
    await f.pass_(6)
    f.skip(3600)
    f.on = {1, 2}
    await f.pass_(6)
    told = [r for _, _, t in f.log for r in t]
    assert any("Plate changer empty" in r for r in told), f.dump()
    assert any("Offline" in r for r in told), f.dump()
