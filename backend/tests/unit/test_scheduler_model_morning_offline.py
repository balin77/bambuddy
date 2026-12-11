"""A model job's "Offline" is not told again as printers come on one by one.

Morning on a farm: the "Any X1C" job was told at night that its printers are off.
X1C-1 comes on first, lacks the colour (a filament wait), then takes another job.
The filament wait giving way to "Busy | Offline" asks for nothing new.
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


def _reasons(waiting):
    return [c.kwargs["waiting_reason"] for c in waiting.await_args_list]


async def _morning(ctx, scheduler, waiting):
    seen = []
    steps = [
        (set(), set()),  # night: all off
        ({1}, {1}),  # X1C-1 on, idle, lacks the colour
        ({1}, set()),  # X1C-1 takes another job
        ({1, 2}, set()),  # X1C-2 on, prints
        ({1, 2}, {1}),  # X1C-1 done, idle, still lacks the colour
        ({1, 2}, set()),  # X1C-1 prints again
        ({1, 2, 3}, set()),  # X1C-3 on, prints
    ]
    for on, idle in steps:
        await _run(
            ctx,
            scheduler,
            waiting=waiting,
            connected=lambda pid, s=on: pid in s,
            idle=lambda pid, s=idle: pid in s,
            unmatched_on={1},
        )
        seen.append(seen_reason := (await _get(ctx, 1)).waiting_reason)
        assert seen_reason is not None
    return seen


@pytest.mark.asyncio
@pytest.mark.parametrize("mode_on", [True, False])
async def test_offline_not_retold_as_printers_come_on(ctx, mode_on):
    await _mode(ctx, on=mode_on, hours="48" if mode_on else None)
    await _add_item(ctx)  # Any X1C, id 1
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    seen = await _morning(ctx, scheduler, waiting)
    told = [r for r in _reasons(waiting) if "Offline" in r and "filament" not in r.lower()]
    assert len(told) == 1, f"offline told {len(told)} times: {told}\nreasons: {seen}\nall: {_reasons(waiting)}"
