"""An idle printer without the colour whose Wi-Fi drops now and then.

X1C-2 and X1C-3 print other jobs all morning. X1C-1 stands idle without the job's
colour and its Wi-Fi drops and comes back every few passes. The job's reason
switches between "Waiting for filament: X1C-1 ..." and "... | Offline: X1C-1".
Both asks were told in the first minutes; within the retell window neither is news.
"""

import pytest

from backend.tests.unit.test_scheduler_model_farm_day_simulation import Farm, _add_item, _mode, ctx  # noqa: F401


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48"])
@pytest.mark.parametrize("period", [1, 2, 4])
async def test_flaky_idle_printer_is_not_told_every_flap(ctx, mode, period):
    await _mode(ctx, on=mode != "off", hours="48" if mode != "off" else None)
    f = Farm(ctx)
    f.job = await _add_item(ctx)  # Any X1C
    f.unmatched = {1}
    f.idle = {1}
    for r in range(40 // period):
        f.on = {1, 2, 3} if r % 2 == 0 else {2, 3}
        await f.pass_(period)
    storms, lost = f.analyse()
    told = [(int(t - f.log[0][0]), r) for t, _, ts in f.log for r in ts]
    assert not storms, f"{len(told)} notices in 20 minutes:\n" + "\n".join(map(str, told))
