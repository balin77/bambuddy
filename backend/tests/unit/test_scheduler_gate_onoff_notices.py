"""A failed printer switched on and off tells a gated job once."""

from datetime import datetime, timezone

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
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
@pytest.mark.parametrize("bound", [False, True])
async def test_failed_printer_flapping_tells_once(ctx, bound):
    """X1C-1 failed; X1C-2/3 print. X1C-1 goes off, on, off: one notice in all."""
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 1)
    fields = {"printer_id": 1, "skip_filament_check": True} if bound else {}
    item_id = await _add_item(ctx, target_model="X1C", require_previous_success=True, **fields)
    scheduler = PrintScheduler()
    told, reasons = [], []
    for online in (True, True, False, True, False, True):
        r = await _run(
            ctx,
            scheduler,
            idle=lambda pid: pid == 1,
            connected=(lambda pid: True) if online else (lambda pid: pid != 1),
        )
        told += [c.kwargs.get("waiting_reason") for c in r.waiting.await_args_list]
        reasons.append((await _get(ctx, item_id)).waiting_reason)
    assert len(told) == 1, (told, reasons)
