"""After a restart a new request of a waiting model job is told, the old one is not.

Mode off, "Any X1C": X1C-2's plate changer is empty (told), X1C-1/X1C-3 print.
Bambuddy restarts. 30 minutes later X1C-1 finishes and lacks the job's colour:
"Waiting for filament: X1C-1 (needs PLA #FFFFFF) | Plate changer empty: X1C-2 | ..."
is news (a filament to load) and is told. When X1C-1 prints again, the reason falls
back to "Plate changer empty: X1C-2 | ..." (told before the restart), which is not.
"""

import pytest

from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _add_item, _mode, ctx  # noqa: F401
from backend.tests.unit.test_scheduler_model_farm_day_simulation import Farm


@pytest.mark.asyncio
@pytest.mark.parametrize("restart", [False, True])
async def test_new_filament_ask_after_restart_is_told(ctx, restart):
    await _mode(ctx, on=False, hours=None)
    f = Farm(ctx)
    f.job = await _add_item(ctx)
    f.on = {1, 2, 3}
    f.unmatched = {1}
    await f.plates_set(2, 0)
    f.idle = {2}
    await f.pass_(3)
    assert any("Plate changer empty" in r for _, _, t in f.log for r in t)
    if restart:
        f.restart()
        await f.pass_(2)
    f.skip(1800)
    f.idle = {1, 2}  # X1C-1 finished, lacks the colour
    n = len(f.log)
    await f.pass_(3)
    told_filament = [r for _, _, t in f.log[n:] for r in t]
    f.idle = {2}  # X1C-1 prints again
    m = len(f.log)
    await f.pass_(3)
    told_after = [r for _, _, t in f.log[m:] for r in t]
    assert any(r.startswith("Waiting for filament") for r in told_filament), f.dump()
    assert not told_after, f"old request told again: {told_after}\n{f.dump()}"
