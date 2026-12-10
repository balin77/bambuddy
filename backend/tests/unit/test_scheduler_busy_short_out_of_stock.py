"""Filament Out of Stock is told for a pinned job first seen on a busy printer.

The busy short-spool hold names a filament with none left in inventory; the
idle path later sees that wording in the saved reason and stays quiet, so the
busy path has to tell it.
"""

from unittest.mock import AsyncMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_busy_short_spool import _deficit_for, _mapping
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)

pytestmark = pytest.mark.asyncio

_FORCED = [{"slot_id": 2, "type": "PLA", "color": "#6B3E26", "color_name": "Earth Brown", "force_color_match": True}]


async def test_out_of_stock_told_after_busy_then_idle(ctx):
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    out_of_stock = AsyncMock()

    async def unmatched_requirements(db, item, printer_id, mapping):
        return [dict(r) for r in _FORCED]

    extra = [
        _deficit_for({item_id}),
        _mapping(),
        patch.object(scheduler, "_unmatched_requirements", AsyncMock(side_effect=unmatched_requirements)),
        patch.object(scheduler, "_no_stock_left", AsyncMock(return_value=True)),
        patch(
            "backend.app.services.notification_service.notification_service.on_filament_out_of_stock",
            out_of_stock,
        ),
    ]
    # Pass 1: the printer is printing something else.
    await _run(ctx, scheduler, idle=lambda pid: False, extra_patches=extra)
    busy_reason = (await _get(ctx, item_id)).waiting_reason
    # Pass 2: the printer is free; the job still waits for the same filament.
    await _run(ctx, scheduler, deficit_items={item_id}, extra_patches=extra)
    idle_reason = (await _get(ctx, item_id)).waiting_reason
    assert "none left in inventory" in idle_reason, idle_reason
    assert out_of_stock.await_count == 1, (
        f"Filament Out of Stock never sent; busy reason was {busy_reason!r}, idle reason {idle_reason!r}"
    )
