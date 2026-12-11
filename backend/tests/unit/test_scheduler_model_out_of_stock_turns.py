"""An "Any X1C" job's Out of Stock is told once while printers take turns.

Another printer's request (plate changer empty, plate to confirm) may stand in
its reason for a pass while the printer that lacks the colour prints; the
shortage is not over then, and is not told again when that printer is idle.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import update

from backend.app.models.printer import Printer
from backend.app.models.settings import Settings
from backend.tests.unit.test_scheduler_model_filament_short_3137 import (
    _add_item,
    _get_item,
    _run,
    queue_db,  # noqa: F401 - fixture
)
from backend.tests.unit.test_scheduler_out_of_stock_3590 import FORCED, MISSING, NOTIFY, _entries, _sched, _set_on


async def _plates(ctx, pid, remaining):
    async with ctx.session_maker() as db:
        await db.execute(update(Printer).where(Printer.id == pid).values(plate_capacity=5, plates_remaining=remaining))
        await db.commit()


@pytest.mark.asyncio
@pytest.mark.parametrize("other", ["plate_changer_empty", "plate_to_confirm"])
async def test_out_of_stock_told_once_while_printers_take_turns(queue_db, other):
    await _set_on(queue_db)
    item_id = await _add_item(queue_db, filament_overrides=json.dumps(FORCED))
    if other == "plate_changer_empty":
        await _plates(queue_db, 2, 0)  # X1C-2's plate changer is empty (it has the colour)
    else:
        async with queue_db.session_maker() as db:
            db.add(Settings(key="require_plate_clear", value="true"))
            await db.commit()
    scheduler = _sched()
    notify = AsyncMock()
    # Only X1C-1 lacks the colour.
    pairs = MagicMock(side_effect=lambda pid, *a, **k: [(MISSING[0], FORCED[0])] if pid == 1 else [])
    reasons = []
    for turn in range(6):
        idle = {1} if turn % 2 == 0 else {2}
        plate = MagicMock(side_effect=lambda pid, idle=idle: other == "plate_to_confirm" and pid in idle and pid == 2)
        with (
            patch.object(scheduler, "_missing_force_color_pairs", pairs),
            _entries((0, 0.0)),
            patch(NOTIFY, notify),
            patch("backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear", plate),
        ):
            await _run(queue_db, scheduler, short=set(), launched=MagicMock(), idle=lambda pid, idle=idle: pid in idle)
        reasons.append((await _get_item(queue_db, item_id)).waiting_reason)
    assert notify.await_count == 1, "\n".join(reasons)
