"""Queue Job Waiting with loaded filament first on, over many passes.

Uses the farm-day simulator (`Farm`). Each test states what it expects.
"""

import pytest

from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _add_item, _get, _mode, ctx  # noqa: F401
from backend.tests.unit.test_scheduler_model_farm_day_simulation import Farm


def _notices(f: Farm) -> list[tuple[float, str]]:
    t0 = f.log[0][0]
    return [(t - t0, r) for t, _, told in f.log for r in told]


@pytest.mark.asyncio
@pytest.mark.parametrize("age", [10, 50])
async def test_two_model_job_filament_wait_told_once_with_mode_on(ctx, age):
    """An X1C-or-P1S job; X1C-1 and P1S-5 lack the colour and stand idle in turns, all else prints.

    Only a filament wait, so with the mode on it is told once (start/priority), like a one-model job:
    `_without_filament_wait` drops the filament wait inside each "<model>: " part of a two-model
    reason ("X1C: Waiting for filament: …; P1S: Busy: …").
    """
    await _mode(ctx, on=True, hours="48")
    f = Farm(ctx)
    f.job = await _add_item(ctx, variants=["X1C", "P1S"], age_hours=age)
    f.on = {1, 2, 3, 4, 5}
    f.unmatched = {1, 5}
    for r in range(40):  # two hours
        f.idle = [{1}, set(), {5}, set()][r % 4]
        await f.pass_(3)
    told = _notices(f)
    expected = 0 if age == 10 else 1  # 48 h limit: told only when priority is reached
    assert len(told) == expected, "\n".join(f"{t:.0f}s {r}" for t, r in told)


@pytest.mark.asyncio
async def test_one_model_job_same_pattern_is_told_once(ctx):
    """Control: the same pattern for a one-model job is told once (priority)."""
    await _mode(ctx, on=True, hours="48")
    f = Farm(ctx)
    f.job = await _add_item(ctx, age_hours=50)
    f.on = {1, 2, 3}
    f.unmatched = {1, 2}
    for r in range(40):
        f.idle = [{1}, set(), {2}, set()][r % 4]
        await f.pass_(3)
    assert len(_notices(f)) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["on48", "off"])
async def test_copies_waiting_for_the_same_offline_printer_told_once_a_pass(ctx, mode):
    """Two "Any X1C" copies queued 10 h apart; X1C-1 idle lacking the colour, X1C-3 off without a plug.

    Decided: jobs of one model waiting for the identical reason are told once a pass. With the
    mode on and a limit, the reasons differ only in the countdown (" · priority in 38 h" /
    " · priority in 28 h"): the copies' "Offline, no Auto On smart plug" is still told once.
    """
    await _mode(ctx, on=mode != "off", hours="48" if mode != "off" else None)
    f = Farm(ctx)
    f.job = await _add_item(ctx, age_hours=10)
    await _add_item(ctx, age_hours=20)
    f.on = {1, 2}
    f.unmatched = {1}
    f.idle = {1}
    await f.pass_(3)
    assert len(_notices(f)) == 1, "\n".join(r for _, r in _notices(f))
