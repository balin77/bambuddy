"""A free printer whose last print failed is not held for filament.

Loaded filament first on. X1C-1 and X1C-3 are busy; X1C-2 is idle and short,
but its last print failed. A filament hold there would offer Print anyway on
it, and the job bound there would be skipped as "Previous print failed or was
aborted"; loading a spool there would not start it either.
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


@pytest.mark.asyncio
async def test_failed_short_printer_gets_no_filament_hold(ctx):
    await _mode(ctx, on=True)
    async with ctx.session_maker() as db:
        db.add(PrintQueueItem(status="failed", position=0, printer_id=2, completed_at=datetime.now(timezone.utc)))
        await db.commit()
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()

    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={2}, idle=lambda pid: pid == 2)

    item = await _get(ctx, item_id)
    holds = scheduler.filament_holds_snapshot().get(item_id, [])
    assert 2 not in {h.printer_id for h in holds}, (item.waiting_reason, holds)
