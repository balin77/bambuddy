"""Out of Stock after a restock while the job keeps waiting (#3590).

An "Any X1C" job is told Out of Stock. The user buys a spool (stock 1): the
reason loses the suffix, the job still waits (the colour is not loaded). The
spool is used up / removed (stock 0 again): the shortage is back and is told
again, for a model job as for a pinned one.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import _NO_STOCK_SUFFIX
from backend.tests.unit.test_scheduler_model_filament_short_3137 import (
    _add_item,
    _get_item,
    _run,
    queue_db,  # noqa: F401 - fixture
)
from backend.tests.unit.test_scheduler_out_of_stock_3590 import FORCED, MISSING, NOTIFY, _entries, _sched, _set_on


@pytest.mark.asyncio
async def test_model_job_told_again_after_restock_then_exhausted(queue_db):
    await _set_on(queue_db)
    item_id = await _add_item(queue_db, filament_overrides=json.dumps(FORCED))
    scheduler = _sched()
    notify = AsyncMock()
    pairs = MagicMock(return_value=[(MISSING[0], FORCED[0])])
    reasons = []
    for stock in [(0, 0.0), (1, 1000.0), (1, 1000.0), (0, 0.0)]:
        with patch.object(scheduler, "_missing_force_color_pairs", pairs), _entries(stock), patch(NOTIFY, notify):
            await _run(queue_db, scheduler, short=set(), launched=MagicMock(), idle=lambda pid: True)
        reasons.append((await _get_item(queue_db, item_id)).waiting_reason)
    assert _NO_STOCK_SUFFIX in reasons[0]
    assert _NO_STOCK_SUFFIX not in reasons[1]
    assert _NO_STOCK_SUFFIX in reasons[3]
    assert notify.await_count == 2, "\n".join(map(str, reasons))


# The pinned branch in the same scenario (for comparison: it forgets on an empty shortage).
from backend.app.services.inventory_stock import StockEntry  # noqa: E402
from backend.app.services.print_scheduler import PrintScheduler  # noqa: E402
from backend.tests.unit import test_scheduler_loaded_filament_first_3587 as ff  # noqa: E402
from backend.tests.unit.test_pinned_inventory_filament_3649 import (  # noqa: E402
    NOTIFY as PNOTIFY,  # noqa: E402
    PICK,
    STOCK,
)
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import ctx  # noqa: E402,F401
from backend.tests.unit.test_scheduler_pinned_out_of_stock_switch_off import READING  # noqa: E402


@pytest.mark.asyncio
async def test_pinned_job_told_again_after_restock_then_exhausted(ctx):
    await ff._mode(ctx, hours="None")
    await ff._set(ctx, "filament_override_inventory", "true")
    item_id = await ff._add_item(ctx, printer_id=1, filament_overrides=json.dumps([PICK]), ams_mapping=json.dumps([-1]))
    scheduler = PrintScheduler()
    notify = AsyncMock()
    reasons = []
    for count in (0, 1, 0):
        entries = [StockEntry("PLA", "#C0392B", "GFA00", "", "", None, None, None, count, 1000.0 * count)]
        extra = [
            patch(STOCK, AsyncMock(return_value=entries)),
            patch(PNOTIFY, notify),
            patch.object(scheduler, "_tray_reading", MagicMock(return_value=READING)),
        ]
        await ff._run(ctx, scheduler, real_unmatched=True, idle=lambda pid: True, extra_patches=extra)
        reasons.append((await ff._get(ctx, item_id)).waiting_reason)
    assert notify.await_count == 2, "\n".join(map(str, reasons))
