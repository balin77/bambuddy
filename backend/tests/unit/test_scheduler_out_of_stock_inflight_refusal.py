"""Out of Stock is not told again after an upload that outlasted a pass is refused.

Same farm as test_scheduler_out_of_stock_refused_upload: "Any X1C" forces Earth
Brown (none left); X1C-1 lacks it, X1C-2 has it but refuses uploads. Here the
upload to X1C-2 takes longer than one scheduler pass (a large file, a slow or
failing SD card): during it the row is in `_inflight` (and `dispatching_at` is
set), so the pass does not select it. It has not left the queue: the refusal
hands it back, and the shortage told before is not told again.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.tests.unit.test_scheduler_model_filament_short_3137 import (
    _add_item,
    _get_item,
    _run,
    queue_db,  # noqa: F401 - fixture
)
from backend.tests.unit.test_scheduler_out_of_stock_3590 import FORCED, MISSING, NOTIFY, _entries, _sched, _set_on
from backend.tests.unit.test_scheduler_out_of_stock_refused_upload import _refuse


@pytest.mark.asyncio
async def test_out_of_stock_not_retold_after_slow_refused_upload(queue_db):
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
        # The upload is still running when the next pass starts.
        scheduler._inflight[item_id] = (MagicMock(), 2)
        await pass_({1})
        scheduler._inflight.pop(item_id, None)
        await _refuse(queue_db, scheduler, item_id, 2)
        await pass_({1})  # back to waiting on X1C-1
        await pass_({1})
    told = notify.await_count
    assert told == 1, f"Out of Stock told {told}x; stock never changed:\n" + "\n".join(map(str, reasons))
