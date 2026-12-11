"""A bound model job the user held for manual start keeps it when its printer's
last print fails.

A job for any X1C is bound to X1C-1 (Print anyway at Start, say). The operator
then holds it with the Queue page's bulk edit ("Require manual start: yes"),
which sets manual_start without touching the printer. A print fails on X1C-1.
The job goes back to its model but still waits for Start: it is not sent to
X1C-2 without anyone pressing it.
"""

from datetime import datetime, timezone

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
async def test_user_staged_bound_model_job_is_not_started_by_the_release(ctx):
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 1)
    item_id = await _add_item(ctx, target_model="X1C", printer_id=1, require_previous_success=True, manual_start=True)
    scheduler = PrintScheduler()
    dispatched: list[int] = []
    for _ in range(2):
        result = await _run(ctx, scheduler, idle=lambda pid: pid == 2)
        dispatched += _dispatched(result)
    item = await _get(ctx, item_id)
    assert item_id not in dispatched, "staged job was sent without a manual start"
    assert item.manual_start, (item.printer_id, item.manual_start, item.waiting_reason)
