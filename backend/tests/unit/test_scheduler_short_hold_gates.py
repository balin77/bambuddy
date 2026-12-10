"""A waiting job's short spool stays on the To do list behind other printer gates.

As while the plate waits for confirmation: an empty plate changer (pinned and
"Any <model>") or a sensor interlock holding a pinned printer. The person
refilling plates or closing the door can swap the spool at the same visit.
"""

from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import update

from backend.app.models.printer import Printer
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_busy_short_spool import _deficit_for, _mapping
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _get,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)


async def _empty_changer(ctx, pid):
    async with ctx.session_maker() as db:
        await db.execute(update(Printer).where(Printer.id == pid).values(plate_capacity=5, plates_remaining=0))
        await db.commit()


@pytest.mark.asyncio
async def test_pinned_short_hold_survives_an_empty_plate_changer(ctx):  # noqa: F811
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    # Printing: recorded.
    await _run(ctx, scheduler, idle=lambda pid: False, extra_patches=[_deficit_for({item_id}), _mapping()])
    assert scheduler.filament_holds_snapshot().get(item_id)
    # Print over, its plate changer is now empty.
    await _empty_changer(ctx, 1)
    await _run(ctx, scheduler, extra_patches=[_deficit_for({item_id}), _mapping()])
    assert scheduler.filament_holds_snapshot().get(item_id), "short spool dropped while the plate changer is empty"


@pytest.mark.asyncio
async def test_model_short_hold_survives_an_empty_plate_changer(ctx):  # noqa: F811
    await _mode(ctx)
    item_id = await _add_item(ctx)  # Any X1C
    scheduler = PrintScheduler()
    short = {item_id: {1, 2, 3}}
    await _run(ctx, scheduler, short=short, extra_patches=[_deficit_for({item_id}), _mapping()])
    assert {h.printer_id for h in scheduler.filament_holds_snapshot().get(item_id, [])} == {1, 2, 3}
    await _empty_changer(ctx, 1)
    await _run(ctx, scheduler, short=short, extra_patches=[_deficit_for({item_id}), _mapping()])
    assert 1 in {h.printer_id for h in scheduler.filament_holds_snapshot().get(item_id, [])}


@pytest.mark.asyncio
async def test_pinned_short_hold_survives_an_interlock(ctx):  # noqa: F811
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    await _run(ctx, scheduler, extra_patches=[_deficit_for({item_id}), _mapping()])
    assert scheduler.filament_holds_snapshot().get(item_id)
    door = patch(
        "backend.app.services.print_scheduler.ha_sensor_manager.blocked_printers",
        AsyncMock(return_value={1: "Enclosure Door"}),
    )
    await _run(ctx, scheduler, extra_patches=[_deficit_for({item_id}), _mapping(), door])
    assert scheduler.filament_holds_snapshot().get(item_id), "short spool dropped while the door is open"
