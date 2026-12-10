"""An "Any X1C" job told about one short spool, edited to a colour whose spool is short too."""

import json
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import ShortTray, TodoFilament
from backend.tests.unit.test_scheduler_busy_short_spool import PINK, _trays
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _get,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)

BLUE = {"slot_id": 1, "type": "PLA", "color": "#0000FF", "color_name": "Blue", "force_color_match": True}


def _short(color, name):
    async def short_filaments(self, db, item, pid):
        return [TodoFilament("PLA", color, name, short=True, short_trays=(ShortTray(0, 3, 0.0),), required_grams=260.0)]

    return patch.object(PrintScheduler, "_short_filaments_on", short_filaments)


@pytest.mark.asyncio
async def test_edited_model_job_new_short_spool_is_told(ctx):
    await _mode(ctx)
    item_id = await _add_item(ctx, filament_overrides=json.dumps([PINK]))
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    for _ in range(2):
        await _run(
            ctx,
            scheduler,
            waiting=waiting,
            short={item_id: {2}},
            idle=lambda pid: pid == 2,
            extra_patches=[_trays(), _short("#F4A7B9", "Sakura Pink")],
        )
    assert waiting.await_count == 1

    # The user edits the job to blue (X1C-3 has blue loaded) and that spool is short as well.
    async with ctx.session_maker() as db:
        it = (await db.execute(select(PrintQueueItem).where(PrintQueueItem.id == item_id))).scalar_one()
        it.filament_overrides = json.dumps([BLUE])
        await db.commit()
    scheduler.forget_job(item_id)
    for _ in range(2):
        await _run(
            ctx,
            scheduler,
            waiting=waiting,
            short={item_id: {3}},
            idle=lambda pid: pid == 3,
            extra_patches=[_trays(), _short("#0000FF", "Blue")],
        )
    assert waiting.await_count == 2
