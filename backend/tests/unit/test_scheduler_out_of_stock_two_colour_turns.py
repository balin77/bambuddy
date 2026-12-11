"""Out of Stock of a model job with two forced colours, both none left, while
printers that lack different ones take turns (#3590).

X1C-1 lacks both colours, X1C-2 lacks only Earth Brown (it has Lava Red loaded),
X1C-3 has both loaded (its last spools; the inventory counts none left) and
prints all day. X1C-1 and X1C-2 take turns: one idle, then both printing
other jobs, then the other idle. The stock never changes, so Out of Stock
should be told once.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.inventory_stock import StockEntry
from backend.app.services.print_scheduler import _NO_STOCK_SUFFIX
from backend.tests.unit.test_scheduler_model_filament_short_3137 import (
    _add_item,
    _get_item,
    _run,
    queue_db,  # noqa: F401 - fixture
)
from backend.tests.unit.test_scheduler_out_of_stock_3590 import ENTRIES, NOTIFY, _sched, _set_on

BROWN = {"slot_id": 1, "type": "PLA", "color": "#8B5A2B", "color_name": "Earth Brown", "force_color_match": True}
RED = {"slot_id": 2, "type": "PLA", "color": "#ED2F2E", "color_name": "Lava Red", "force_color_match": True}
STOCK = [
    StockEntry("PLA", "#8B5A2B", "", "", "", None, None, None, 0, 0.0),
    StockEntry("PLA", "#ED2F2E", "", "", "", None, None, None, 0, 0.0),
]


@pytest.mark.asyncio
async def test_two_colours_told_once_while_printers_take_turns(queue_db):
    await _set_on(queue_db)
    item_id = await _add_item(queue_db, filament_overrides=json.dumps([BROWN, RED]))
    scheduler = _sched()
    notify = AsyncMock()

    def pairs(pid, *a, **k):
        if pid == 3:
            return []
        if pid == 2:
            return [("PLA (Earth Brown)", BROWN)]
        return [("PLA (Earth Brown)", BROWN), ("PLA (Lava Red)", RED)]

    reasons = []
    # X1C-3 has both and always prints; X1C-1 / X1C-2 take turns with all-busy passes between.
    for idle in [{1}, set(), {2}, set(), {1}, set(), {2}, set(), {1}]:
        with (
            patch.object(scheduler, "_missing_force_color_pairs", MagicMock(side_effect=pairs)),
            patch.object(scheduler, "_get_missing_filament_types", MagicMock(return_value=[])),
            patch(ENTRIES, AsyncMock(return_value=STOCK)),
            patch(NOTIFY, notify),
        ):
            await _run(queue_db, scheduler, short=set(), launched=MagicMock(), idle=lambda pid, idle=idle: pid in idle)
        reasons.append((await _get_item(queue_db, item_id)).waiting_reason)
    assert any(_NO_STOCK_SUFFIX in (r or "") for r in reasons), "\n".join(map(str, reasons))
    told = [c.kwargs.get("filament") for c in notify.await_args_list]
    assert notify.await_count == 1, f"told {notify.await_count}x {told}:\n" + "\n".join(map(str, reasons))
