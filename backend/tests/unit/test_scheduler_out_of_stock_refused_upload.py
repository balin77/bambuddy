"""Out of Stock of a model job is not told again after a refused upload (#3590).

"Any X1C" forces Earth Brown, none left in the inventory. X1C-1 lacks it,
X1C-2 has it loaded (an untracked or used-up spool). X1C-2 refuses uploads
(SD card): each time its backoff ends it is matched, the refusal hands the
job back with no reason, and the next pass names the shortage again on X1C-1.
Nothing in the stock changed, so Out of Stock is told once.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from backend.app.models.print_queue import PrintQueueItem
from backend.app.models.printer import Printer
from backend.app.services.bambu_ftp import FtpFailureKind
from backend.tests.unit.test_scheduler_model_filament_short_3137 import (
    _add_item,
    _get_item,
    _run,
    queue_db,  # noqa: F401 - fixture
)
from backend.tests.unit.test_scheduler_out_of_stock_3590 import FORCED, MISSING, NOTIFY, _entries, _sched, _set_on


async def _refuse(ctx, scheduler, item_id, pid):
    async with ctx.session_maker() as db:
        item = (await db.execute(select(PrintQueueItem).where(PrintQueueItem.id == item_id))).scalar_one()
        printer = (await db.execute(select(Printer).where(Printer.id == pid))).scalar_one()
        with (
            patch("backend.app.services.notification_service.notification_service.on_queue_job_waiting", AsyncMock()),
            patch("backend.app.services.print_scheduler.ws_manager.send_queue_item_failed", AsyncMock()),
        ):
            await scheduler._requeue_after_upload_refused(db, item, printer, "refused", None, FtpFailureKind.STORAGE)
    # The backoff window is over by the next cycle.
    scheduler._upload_backoff.clear()


@pytest.mark.asyncio
async def test_out_of_stock_not_retold_after_each_refused_upload(queue_db):
    await _set_on(queue_db)
    item_id = await _add_item(queue_db, filament_overrides=json.dumps(FORCED))
    scheduler = _sched()
    notify = AsyncMock()
    pairs = MagicMock(side_effect=lambda pid, *a, **k: [(MISSING[0], FORCED[0])] if pid == 1 else [])
    reasons = []

    async def pass_(idle):
        with (
            patch.object(scheduler, "_missing_force_color_pairs", pairs),
            patch.object(scheduler, "_get_missing_filament_types", MagicMock(return_value=[])),
            _entries((0, 0.0)),
            patch(NOTIFY, notify),
        ):
            await _run(queue_db, scheduler, short=set(), launched=MagicMock(), idle=lambda pid: pid in idle)
        item = await _get_item(queue_db, item_id)
        reasons.append((item.printer_id, item.waiting_reason))
        return item

    await pass_({1})  # X1C-1 idle, lacks it: told
    await pass_({1})
    for _ in range(3):  # three refusal cycles of X1C-2 during the day
        item = await pass_({1, 2})  # X1C-2 free again: matched
        assert item.printer_id == 2, reasons
        await _refuse(queue_db, scheduler, item_id, 2)
        await pass_({1})  # back to waiting on X1C-1
        await pass_({1})
    told = notify.await_count
    assert told == 1, f"Out of Stock told {told}x; stock never changed:\n" + "\n".join(map(str, reasons))
