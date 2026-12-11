"""A bound model job goes back to its model at once when its printer's last
print failed, not after that printer is free again.

The job is bound to X1C-1 (Start / Print anyway, or staged by the scheduler)
and a print then fails there. X1C-1 waits for its plate to be cleared, or is
switched off; X1C-2 is free. The job must not wait for X1C-1's plate, its
power or a smart plug switching it on: it goes to X1C-2.
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _dispatched,
    _get,
    _mode,
    _run,
    ctx,
)


async def _fail_last_on(ctx, printer_id):
    async with ctx.session_maker() as db:
        db.add(
            PrintQueueItem(status="failed", position=0, printer_id=printer_id, completed_at=datetime.now(timezone.utc))
        )
        await db.commit()


@pytest.mark.asyncio
async def test_bound_job_not_released_while_failed_printer_waits_for_plate_clear(ctx):
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 1)
    item_id = await _add_item(ctx, target_model="X1C", printer_id=1, require_previous_success=True)
    scheduler = PrintScheduler()

    def idle(pid, *a, ignore_plate_clear=False, **k):
        # X1C-1 failed: FAILED state, plate gate set. X1C-2 free. X1C-3 printing.
        if pid == 1:
            return ignore_plate_clear
        return pid == 2

    plate = patch.object(scheduler, "_is_printer_idle", MagicMock(side_effect=idle))
    for _ in range(2):
        result = await _run(ctx, scheduler, extra_patches=(plate,))
    item = await _get(ctx, item_id)
    assert item.printer_id != 1 or item_id in _dispatched(result), (
        item.status,
        item.printer_id,
        item.waiting_reason,
    )


@pytest.mark.asyncio
async def test_bound_job_not_released_while_failed_printer_is_switched_off(ctx):
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 1)
    item_id = await _add_item(ctx, target_model="X1C", printer_id=1, require_previous_success=True)
    scheduler = PrintScheduler()

    for _ in range(2):
        await _run(ctx, scheduler, idle=lambda pid: pid == 2, connected=lambda pid: pid != 1)
    item = await _get(ctx, item_id)
    assert item.printer_id != 1, (item.status, item.printer_id, item.waiting_reason)
