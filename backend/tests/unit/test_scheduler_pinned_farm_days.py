"""A pinned job over two farm days (mode on and off).

Its printer X1C-1 lacks the job's colour. Day: it alternates between printing
other jobs and standing idle; evening: switched off; morning: on again. The job
asks for the same things all along (switch on, load the colour), so each ask is
told at most once per offline spell.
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
@pytest.mark.parametrize("mode_on", [True, False])
async def test_pinned_job_two_days(ctx, mode_on):
    await _mode(ctx, on=mode_on, hours="48" if mode_on else None)
    job = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    seen = []
    for _day in range(2):
        for idle in (True, False) * 4:  # day
            await _run(ctx, scheduler, waiting=waiting, idle=lambda pid, i=idle: i, unmatched_items={job})
            seen.append((await _get(ctx, job)).waiting_reason)
        for _ in range(3):  # night
            await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: False, unmatched_items={job})
            seen.append((await _get(ctx, job)).waiting_reason)
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    offline = [t for t in told if "Offline" in t]
    other = [t for t in told if "Offline" not in t]
    assert len(offline) <= 2 and len(other) <= 2, "\n".join(told) + "\n---\n" + "\n".join(map(str, seen))
