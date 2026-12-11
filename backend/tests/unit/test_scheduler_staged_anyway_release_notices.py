"""Notices after Print anyway at Start on a model job held on its printer, noted
for that printer or not, then a refused upload or the printer's failed print
sends it back to its model."""

import pytest
from sqlalchemy import update

from backend.app.models.print_queue import PrintQueueItem
from backend.tests.unit.test_scheduler_gate_release_notices_day import _fail_last_on, _farm
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _get
from backend.tests.unit.test_scheduler_model_notice_matrix import ctx  # noqa: F401


async def _start_anyway(f, pid, bound):
    """State POST /queue/{id}/start?skip_filament_check=true leaves for a job held on pid."""
    async with f.ctx.session_maker() as db:
        await db.execute(
            update(PrintQueueItem)
            .where(PrintQueueItem.id == f.jobs[0])
            .values(
                printer_id=pid, manual_start=False, filament_short=False, skip_filament_check=True, waiting_reason=None
            )
        )
        await db.commit()
    f.scheduler.forget_job(f.jobs[0])
    f.scheduler.note_sent_anyway(pid, f.jobs[0])
    if bound:  # 512fdee88: now also for a missing-filament / manual-start hold
        f.scheduler.note_bound_at_start(f.jobs[0], pid)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48"])
@pytest.mark.parametrize("after", ["refuse", "fail"])
@pytest.mark.parametrize("gap", [0, 700])
@pytest.mark.parametrize("bound", [False, True])
async def test_staged_missing_anyway_then_back(ctx, mode, after, gap, bound):
    f, _idle_told = await _farm(ctx, mode)
    f.short = set()
    f.unmatched = {1, 2, 3}
    f.idle = set()
    await f.pass_(4)  # waits; told once
    if gap:
        f.skip(gap)
    await _start_anyway(f, 1, bound)
    if after == "refuse":
        await f.refuse(1)
        f.idle = {2}
    else:
        await f.pass_(1)
        await _fail_last_on(ctx, 1)
        f.plate_wait = {1}
        f.idle = {2}
    await f.pass_(10)
    storms, lost = f.analyse(mode != "off")
    assert not storms, "\n".join(storms) + "\n" + f.dump()
    assert not lost, "\n".join(lost) + "\n" + f.dump()
