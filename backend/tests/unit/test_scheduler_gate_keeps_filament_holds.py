"""A free printer of the model whose last print failed does not hide the
filament waits of the model's other printers.

Loaded filament first on. X1C-2's last print failed; X1C-1 and X1C-3 are idle
but their spools are short. Loading a spool on X1C-1 starts the job (the gate
only passes X1C-2 over), so the job waits for filament there and on X1C-3, and
the "To do" list needs those holds.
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
async def test_failed_printer_does_not_hide_the_short_printers(ctx):
    await _mode(ctx, on=True)
    async with ctx.session_maker() as db:
        db.add(PrintQueueItem(status="failed", position=0, printer_id=2, completed_at=datetime.now(timezone.utc)))
        await db.commit()
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()

    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={1, 3})

    item = await _get(ctx, item_id)
    holds = scheduler.filament_holds_snapshot().get(item_id, [])
    assert {h.printer_id for h in holds} == {1, 3}, (item.waiting_reason, holds)
    assert item.waiting_reason.startswith("Not enough PLA on X1C-1 | Not enough PLA on X1C-3"), item.waiting_reason
