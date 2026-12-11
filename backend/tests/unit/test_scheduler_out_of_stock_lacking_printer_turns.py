"""Out of Stock of a model job while its reason alternates between a filament
wait with and without the none-left mark (#3590).

Farm: X1C-1 lacks the forced colour (none left in inventory), X1C-2 has it but
asks something else (a short spool with Loaded filament first on, or a filament
the slot matcher cannot map), X1C-3 has it and prints. X1C-1 takes turns
between idle and printing another job. The shortage never ends (stock stays 0),
so Out of Stock should be told once.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import _NO_STOCK_SUFFIX
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _set
from backend.tests.unit.test_scheduler_model_filament_short_3137 import (
    _add_item,
    _get_item,
    _run,
    queue_db,  # noqa: F401 - fixture
)
from backend.tests.unit.test_scheduler_out_of_stock_3590 import FORCED, MISSING, NOTIFY, _entries, _sched, _set_on


@pytest.mark.asyncio
@pytest.mark.parametrize("other", ["short_spool_filament_first_48h", "short_spool_filament_first_no_limit", "unmapped"])
async def test_out_of_stock_not_retold_while_lacking_printer_takes_turns(queue_db, other):
    await _set_on(queue_db)
    if other.startswith("short_spool"):
        await _set(queue_db, "queue_loaded_filament_first", "true")
        await _set(queue_db, "queue_max_wait_hours", "48" if other.endswith("48h") else "None")
    item_id = await _add_item(queue_db, filament_overrides=json.dumps(FORCED))
    scheduler = _sched()
    notify = AsyncMock()
    pairs = MagicMock(side_effect=lambda pid, *a, **k: [(MISSING[0], FORCED[0])] if pid == 1 else [])

    async def unmatched_on(db, item, pid):
        return ["PETG (Black)"] if other == "unmapped" and pid == 2 else []

    reasons = []
    for turn in range(6):
        idle = {1, 2} if turn % 2 == 0 else {2}
        with (
            patch.object(scheduler, "_missing_force_color_pairs", pairs),
            patch.object(scheduler, "_unmatched_on", AsyncMock(side_effect=unmatched_on)),
            patch.object(scheduler, "_get_missing_filament_types", MagicMock(return_value=[])),
            _entries((0, 0.0)),
            patch(NOTIFY, notify),
        ):
            await _run(
                queue_db,
                scheduler,
                short={2} if other.startswith("short_spool") else set(),
                launched=MagicMock(),
                idle=lambda pid, idle=idle: pid in idle,
            )
        reasons.append((await _get_item(queue_db, item_id)).waiting_reason)
    assert any(_NO_STOCK_SUFFIX in r for r in reasons), "\n".join(map(str, reasons))
    assert notify.await_count == 1, f"told {notify.await_count}x:\n" + "\n".join(map(str, reasons))
