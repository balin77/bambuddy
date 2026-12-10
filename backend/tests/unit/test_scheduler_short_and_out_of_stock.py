"""A pinned job short on a spool and lacking a forced colour none is left of in inventory: Filament Out of Stock is sent."""

from unittest.mock import AsyncMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)

pytestmark = pytest.mark.asyncio

_FORCED = [{"slot_id": 2, "type": "PLA", "color": "#6B3E26", "color_name": "Earth Brown", "force_color_match": True}]


async def test_out_of_stock_is_told_when_a_spool_is_short_too(ctx):
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    out_of_stock = AsyncMock()

    async def unmatched_requirements(db, item, printer_id, mapping):
        return [dict(r) for r in _FORCED]

    await _run(
        ctx,
        scheduler,
        deficit_items={item_id},
        extra_patches=[
            patch.object(scheduler, "_unmatched_requirements", AsyncMock(side_effect=unmatched_requirements)),
            patch.object(scheduler, "_no_stock_left", AsyncMock(return_value=True)),
            patch(
                "backend.app.services.notification_service.notification_service.on_filament_out_of_stock",
                out_of_stock,
            ),
        ],
    )
    reason = (await _get(ctx, item_id)).waiting_reason
    assert "none left in inventory" in reason, reason
    assert out_of_stock.await_count == 1, "Filament Out of Stock not sent when the job is also short on a spool"
