"""A request joining a model job's filament wait is told.

Any X1C job. Pass 1: X1C-1 idle without the colour, the others print (told).
Pass 2: X1C-3 drops offline without an Auto On plug: the filament wait itself is
no news, the offline printer beside it is. Pass 3: X1C-1 prints another job; the
reason "Busy ... | Offline, no Auto On smart plug: X1C-3" has been told by then.
"""

from unittest.mock import AsyncMock

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode_on", [False, True])
async def test_offline_joined_during_filament_wait_is_told_after_it(ctx, mode_on):
    await _mode(ctx, on=mode_on, hours="48" if mode_on else None)
    job = await _add_item(ctx)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    seen = []
    steps = [({1, 2, 3}, True), ({1, 2}, True), ({1, 2}, False)]
    for on, x1_idle in steps:
        await _run(
            ctx,
            scheduler,
            waiting=waiting,
            connected=lambda pid, on=on: pid in on,
            idle=lambda pid, i=x1_idle: pid == 1 and i,
            unmatched_on={1},
        )
        seen.append((await _get(ctx, job)).waiting_reason)
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    assert any("Offline" in t for t in told), f"told: {told}\nreasons: {seen}"
