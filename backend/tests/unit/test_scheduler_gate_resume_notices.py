"""Notices when the gate is cleared by Resume after a forced colour waited on a failed printer."""

import pytest
from sqlalchemy import update

from backend.app.models.print_queue import PrintQueueItem
from backend.tests.unit.test_scheduler_gate_release_notices_day import _bind, _fail_last_on, _farm
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _get
from backend.tests.unit.test_scheduler_model_notice_matrix import ctx  # noqa: F401


async def _resume(ctx, pid):
    async with ctx.session_maker() as db:
        await db.execute(
            update(PrintQueueItem)
            .where(PrintQueueItem.printer_id == pid)
            .where(PrintQueueItem.status.in_(["failed", "aborted"]))
            .values(gate_acknowledged=True)
        )
        await db.commit()


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48", "onNL"])
@pytest.mark.parametrize("bound", [False, True])
@pytest.mark.parametrize("plate_after", [False, True])
async def test_resume_clears_gate_notices(ctx, mode, bound, plate_after):
    f, idle_told = await _farm(ctx, mode)
    if bound:
        await _bind(f, 1)
    await _fail_last_on(ctx, 1)
    f.short = set()
    f.unmatched = {2, 3}
    f.plate_wait = {1}
    f.idle = {2}
    await f.pass_(6)
    item = await _get(ctx, f.jobs[0])
    assert "Last print failed: X1C-1" in (item.waiting_reason or ""), f.dump()
    # Resume from the To do entry; plate still to clear (or already cleared).
    await _resume(ctx, 1)
    if not plate_after:
        f.plate_wait = set()
        f.idle = {1, 2}
    await f.pass_(4)
    if plate_after:
        f.plate_wait = set()
        f.idle = {1, 2}
        await f.pass_(4)
    storms, lost = f.analyse(mode != "off")
    assert not storms, "\n".join(storms) + "\n" + f.dump()
    # Filament-to-filament rewording stays quiet (decided); only other kinds count.
    lost = [
        m for m in lost if "Waiting for filament" not in m.split(" not told")[0] and "#" not in m.split(" not told")[0]
    ]
    assert not lost, "\n".join(lost) + "\n" + f.dump()
