"""A model job the scheduler matched keeps its "Print anyway" when its upload is refused (#3210).

Passes run while the upload is in flight; the job is not one the user bound
to the printer at start, so the release hands it back with skip_filament_check
as it was.
"""

from datetime import datetime
from unittest.mock import MagicMock

import pytest
from sqlalchemy import update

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

pytestmark = pytest.mark.asyncio


@pytest.mark.parametrize("other_pending", [False, True])
async def test_match_survives_the_pass_during_the_upload(ctx, other_pending):
    await _mode(ctx)
    scheduler = PrintScheduler()
    item_id = await _add_item(ctx, skip_filament_check=True)
    first = await _run(ctx, scheduler)
    assert _dispatched(first) == [item_id]
    async with ctx.session_maker() as db:
        row = await db.get(PrintQueueItem, item_id)
        printer_id = row.printer_id

    # The dispatch worker claimed the row and its upload is running.
    async with ctx.session_maker() as db:
        await db.execute(
            update(PrintQueueItem).where(PrintQueueItem.id == item_id).values(dispatching_at=datetime.utcnow())
        )
        await db.commit()
    scheduler._inflight[item_id] = (MagicMock(), printer_id)
    if other_pending:
        # Another job, pinned to a busy printer, so the pass does not return early.
        await _add_item(ctx, printer_id=5, position=2)
    # The fast tick after the dispatch.
    await _run(ctx, scheduler, idle=lambda pid: pid != 5)

    # The upload is refused: the job goes back to the pool.
    scheduler._inflight.pop(item_id)
    async with ctx.session_maker() as db:
        row = await db.get(PrintQueueItem, item_id)
        row.dispatching_at = None
        await db.commit()
        assert await scheduler._release_model_assignment(db, row, printer_id)
    row = await _get(ctx, item_id)
    assert row.printer_id is None
    assert row.skip_filament_check is True, "the scheduler's match was forgotten during the upload"
