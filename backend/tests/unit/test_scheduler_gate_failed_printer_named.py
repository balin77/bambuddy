"""A free printer whose last print failed is named as such next to a filament wait.

X1C-1 and X1C-3 are short, X1C-2 is idle with the filament but its last print
failed. The reason names the filament wait and "Last print failed: X1C-2", not
"Busy: X1C-2": X1C-2 waits for the user, and the Queue page offers Resume.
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
async def test_failed_free_printer_is_not_called_busy(ctx):
    await _mode(ctx, on=True)
    async with ctx.session_maker() as db:
        db.add(PrintQueueItem(status="failed", position=0, printer_id=2, completed_at=datetime.now(timezone.utc)))
        await db.commit()
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()

    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={1, 3})

    item = await _get(ctx, item_id)
    # X1C-2 is idle: calling it busy hides the failed print and the Resume action.
    assert "Busy: X1C-2" not in (item.waiting_reason or ""), item.waiting_reason
