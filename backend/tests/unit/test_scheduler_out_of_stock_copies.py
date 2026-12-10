"""Filament Out of Stock and the short notice across busy and idle passes and copies."""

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


def _extra(scheduler, ids, out_of_stock):
    async def unmatched_requirements(db, item, printer_id, mapping):
        return [dict(r) for r in _FORCED]

    return [
        _deficit_for(set(ids)),
        _mapping(),
        patch.object(scheduler, "_unmatched_requirements", AsyncMock(side_effect=unmatched_requirements)),
        patch.object(scheduler, "_no_stock_left", AsyncMock(return_value=True)),
        patch(
            "backend.app.services.notification_service.notification_service.on_filament_out_of_stock",
            out_of_stock,
        ),
    ]


async def test_busy_idle_flap_tells_out_of_stock_and_short_once(ctx):
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    oos = AsyncMock()
    waiting = AsyncMock()
    for _ in range(3):
        await _run(
            ctx, scheduler, idle=lambda pid: False, waiting=waiting, extra_patches=_extra(scheduler, [item_id], oos)
        )
        await _run(
            ctx, scheduler, deficit_items={item_id}, waiting=waiting, extra_patches=_extra(scheduler, [item_id], oos)
        )
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    assert oos.await_count == 1, oos.await_args_list
    assert len(told) == 1, told
    # Text reads: "...; not loaded: PLA Earth Brown ... (none left in inventory)"
    assert "not loaded:" in told[0] and "Earth Brown" in told[0], told


@pytest.mark.parametrize("busy", [True, False])
async def test_copies_told_out_of_stock_once(ctx, busy):
    await _mode(ctx)
    ids = [await _add_item(ctx, printer_id=1, position=i + 1) for i in range(3)]
    scheduler = PrintScheduler()
    oos = AsyncMock()
    waiting = AsyncMock()
    if busy:
        await _run(ctx, scheduler, idle=lambda pid: False, waiting=waiting, extra_patches=_extra(scheduler, ids, oos))
    else:
        await _run(ctx, scheduler, deficit_items=set(ids), waiting=waiting, extra_patches=_extra(scheduler, ids, oos))
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    assert len(told) == 1, told
    assert oos.await_count == 1, [c.kwargs for c in oos.await_args_list]
