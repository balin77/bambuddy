"""Notices of a model job whose one free printer failed its last print, while
the model's other printers flip between short and busy."""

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


async def _scenario(ctx, hours):
    await _mode(ctx, on=True, hours=hours)
    async with ctx.session_maker() as db:
        db.add(PrintQueueItem(status="failed", position=0, printer_id=2, completed_at=datetime.now(timezone.utc)))
        await db.commit()
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    reasons = []
    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        for _ in range(2):
            # X1C-1 and X1C-3 idle but short: the job waits for filament there.
            await _run(ctx, scheduler, short={1, 3}, waiting=waiting)
            reasons.append((await _get(ctx, item_id)).waiting_reason)
            # X1C-1 and X1C-3 busy printing other jobs: only the gate holds it.
            await _run(ctx, scheduler, short=set(), waiting=waiting, idle=lambda pid: pid == 2)
            reasons.append((await _get(ctx, item_id)).waiting_reason)
    return reasons, [c.kwargs.get("waiting_reason") for c in waiting.call_args_list]


@pytest.mark.asyncio
async def test_gate_flip_notices_no_limit(ctx):
    reasons, calls = await _scenario(ctx, "")
    # One filament-wait notice and one gate notice at most for the same two states.
    assert len(calls) <= 2, calls
