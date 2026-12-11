"""With a limit, a filament wait is told when the job gains priority, not at its start.

An "Any" job sliced for X1C and P1S (two models). X1C-1 stands idle without the
colour, every other printer prints. With "Loaded filament first" and a 48 h limit
a single-model job gets no notice at the start of its filament wait; the
two-model job must not either (its reason only waits for filament and busy printers).
"""

import pytest

from backend.tests.unit.test_scheduler_model_farm_day_simulation import Farm, _add_item, _mode, ctx  # noqa: F401


@pytest.mark.asyncio
@pytest.mark.parametrize("variants", [None, ["X1C", "P1S"]])
async def test_filament_wait_with_limit_not_told_at_start(ctx, variants):
    await _mode(ctx, on=True, hours="48")
    f = Farm(ctx)
    f.job = await _add_item(ctx, **({"variants": variants} if variants else {}))
    f.on = {1, 2, 3, 4, 5}
    f.unmatched = {1}
    f.idle = {1}
    await f.pass_(4)
    told = [r for _, _, t in f.log for r in t]
    assert f.log[-1][1] and "Waiting for filament" in f.log[-1][1], f.dump()
    assert not told, f.dump()


@pytest.mark.asyncio
async def test_two_model_filament_rewording_not_told(ctx):
    """X1C-1 and X1C-2 take turns standing idle without the colour (no limit)."""
    await _mode(ctx, on=True, hours="")
    f = Farm(ctx)
    f.job = await _add_item(ctx, variants=["X1C", "P1S"])
    f.on = {1, 2, 3, 4, 5}
    f.unmatched = {1, 2}
    for r in range(20):
        f.idle = {1} if (r // 3) % 2 == 0 else {1, 2}
        await f.pass_(1)
    storms, _ = f.analyse()
    told = [r for _, _, t in f.log for r in t]
    assert len(told) <= 1, f.dump()


from unittest.mock import AsyncMock  # noqa: E402

from backend.app.services.print_scheduler import PrintScheduler  # noqa: E402
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _get, _run  # noqa: E402


@pytest.mark.asyncio
@pytest.mark.parametrize("variants", [None, ["X1C", "P1S"]])
async def test_short_spool_joining_filament_wait_not_told_as_waiting(ctx, variants):
    """No limit. X1C-1 idle without the colour; then X1C-2 comes idle with a short spool.

    The short spool has its own notice (#3725); the filament wait rewording is no
    Queue Job Waiting news.
    """
    await _mode(ctx, on=True, hours="")
    job = await _add_item(ctx, **({"variants": variants} if variants else {}))
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    reasons = []
    for idle, short in [({1}, set()), ({1}, set()), ({1, 2}, {2}), ({1, 2}, {2})]:
        await _run(
            ctx,
            scheduler,
            waiting=waiting,
            idle=lambda pid, idle=idle: pid in idle,
            unmatched_on={1},
            short=short,
        )
        reasons.append((await _get(ctx, job)).waiting_reason)
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    assert len(told) <= 1, f"told: {told}\nreasons: {reasons}"
