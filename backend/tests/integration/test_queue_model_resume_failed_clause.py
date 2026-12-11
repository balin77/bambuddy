"""The Queue page's model Resume on a "Last print failed:" reason."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.api.routes.print_queue import resume_model_queue_after_failure
from backend.app.core.printer_scope import PrinterScope
from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import _NEXT_MODEL_PART, LAST_PRINT_FAILED_PREFIX, PrintScheduler
from backend.app.services.queue_todo import TodoFilament
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)

PLA = TodoFilament("PLA", "FF0000")


async def _failed_on_2(ctx):
    async with ctx.session_maker() as db:
        db.add(PrintQueueItem(status="failed", position=0, printer_id=2, completed_at=datetime.now(timezone.utc)))
        await db.commit()


async def _resume(ctx, model):
    async with ctx.session_maker() as db:
        return await resume_model_queue_after_failure(model, db, None, PrinterScope())


@pytest.mark.asyncio
async def test_model_resume_clears_named_failed_printer(ctx):
    await _mode(ctx, on=True)
    await _failed_on_2(ctx)
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()
    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={1, 3})
    item = await _get(ctx, item_id)
    assert LAST_PRINT_FAILED_PREFIX + "X1C-2" in (item.waiting_reason or ""), item.waiting_reason

    with patch("backend.app.services.print_scheduler.async_session", ctx.session_maker):
        assert (await _resume(ctx, "X1C"))["acknowledged"] == 1

    launched = MagicMock()
    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={1, 3}, launched=launched)
    item = await _get(ctx, item_id)
    assert item.printer_id == 2, (item.printer_id, item.waiting_reason)


@pytest.mark.asyncio
async def test_cross_model_reason_names_the_failed_printers_model(ctx):
    await _mode(ctx, on=True)
    await _failed_on_2(ctx)
    item_id = await _add_item(ctx, require_previous_success=True, target_model="X1C", variants=["X1C", "P1S"])
    scheduler = PrintScheduler()
    # P1S printers print; X1C-1/3 short; X1C-2 free but its last print failed.
    idle = lambda pid: pid in (1, 2, 3)  # noqa: E731
    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={1, 3}, idle=idle)
    item = await _get(ctx, item_id)
    reason = item.waiting_reason or ""
    # The Queue page reads the model off the "<model>: " part that names the
    # failed printer, whichever variant the item last resolved to.
    x1c_part = next(p for p in _NEXT_MODEL_PART.split(reason) if LAST_PRINT_FAILED_PREFIX in p)
    banner_model = x1c_part.split(": ", 1)[0]
    assert banner_model == "X1C", reason
    with patch("backend.app.services.print_scheduler.async_session", ctx.session_maker):
        await _resume(ctx, banner_model)
    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={1, 3}, idle=idle)
    item = await _get(ctx, item_id)
    assert item.printer_id == 2, (banner_model, item.printer_id, item.waiting_reason)
