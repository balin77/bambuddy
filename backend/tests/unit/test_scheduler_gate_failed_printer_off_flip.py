"""A failed printer switched off does not retell the job as "Offline".

Switched off after its failed print (auto-off after a queue job, or by hand),
it still needs the user's Resume first: switching it on is no new ask.
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import MODEL_GATE_WAIT_REASON, PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)


@pytest.mark.asyncio
@pytest.mark.parametrize("filament_first", [True, False])
async def test_failed_printer_switched_off_is_not_told_again(ctx, filament_first):
    await _mode(ctx, on=filament_first, hours=None)
    async with ctx.session_maker() as db:
        db.add(PrintQueueItem(status="failed", position=0, printer_id=2, completed_at=datetime.now(timezone.utc)))
        await db.commit()
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()
    waiting = AsyncMock()

    await _run(ctx, scheduler, idle=lambda pid: pid == 2, waiting=waiting)
    first = (await _get(ctx, item_id)).waiting_reason
    assert first == MODEL_GATE_WAIT_REASON, first
    assert waiting.await_count == 1

    await _run(ctx, scheduler, idle=lambda pid: False, connected=lambda pid: pid != 2, waiting=waiting)
    second = (await _get(ctx, item_id)).waiting_reason
    assert waiting.await_count == 1, (second, waiting.await_args_list)
