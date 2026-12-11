"""An interlocked printer whose last print failed is not held for filament.

A hold there would offer Print anyway, and the job bound there would be
skipped as "Previous print failed or was aborted" once the interlock lifts.
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import TodoFilament
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)

PLA = TodoFilament("PLA", "FF0000")


async def _failed_on_2(ctx):
    async with ctx.session_maker() as db:
        db.add(PrintQueueItem(status="failed", position=0, printer_id=2, completed_at=datetime.now(timezone.utc)))
        await db.commit()


@pytest.mark.asyncio
async def test_interlocked_failed_printer_gets_no_short_hold(ctx):
    await _mode(ctx, on=True)
    await _failed_on_2(ctx)
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()
    interlock = patch(
        "backend.app.services.print_scheduler.ha_sensor_manager.blocked_printers",
        AsyncMock(return_value={2: "Door open"}),
    )
    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={2}, idle=lambda pid: pid == 2, extra_patches=(interlock,))

    item = await _get(ctx, item_id)
    holds = scheduler.filament_holds_snapshot().get(item_id, [])
    # A hold on X1C-2 offers Print anyway there; the job would be skipped.
    assert 2 not in {h.printer_id for h in holds}, (item.waiting_reason, holds)
