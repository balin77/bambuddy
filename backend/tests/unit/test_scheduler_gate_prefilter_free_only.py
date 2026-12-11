"""Only free printers are passed over for a failed last print before the matcher.

A switched-off printer is named for its failed print but is not free, and one
printing outside the queue stays "Busy": neither reads "The last print failed
on every free matching printer".
"""

from datetime import datetime, timezone

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import MODEL_GATE_WAIT_REASON, PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)


async def _fail_last_on(ctx, printer_id):
    async with ctx.session_maker() as db:
        db.add(
            PrintQueueItem(status="failed", position=0, printer_id=printer_id, completed_at=datetime.now(timezone.utc))
        )
        await db.commit()


@pytest.mark.asyncio
async def test_offline_failed_printer_is_not_called_free(ctx):
    """X1C-1 and X1C-3 print, X1C-2 is switched off; its last print failed."""
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 2)
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()

    await _run(ctx, scheduler, idle=lambda pid: False, connected=lambda pid: pid != 2)

    reason = (await _get(ctx, item_id)).waiting_reason or ""
    assert reason != MODEL_GATE_WAIT_REASON, reason
    # Switched off, it is not free: named for its failed print, which the
    # user resumes first, without a filament wait or an Offline ask.
    assert "Last print failed: X1C-2" in reason, reason


@pytest.mark.asyncio
async def test_printing_failed_printer_keeps_busy_only_and_quiet(ctx):
    """All three X1Cs print; X1C-2 prints a job started outside the queue after a failed queue job."""
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 2)
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()

    result = await _run(ctx, scheduler, idle=lambda pid: False)

    reason = (await _get(ctx, item_id)).waiting_reason or ""
    assert not result.waiting.await_count, (reason, result.waiting.await_args_list)
    assert reason != MODEL_GATE_WAIT_REASON, reason


@pytest.mark.asyncio
async def test_cross_model_failed_clause_names_the_other_model(ctx):
    """X1C first, P1S second. X1Cs print; P1S-4 idle but failed, P1S-5 lacks filament.

    The reason carries "P1S: ... Last print failed: P1S-4" while the item's
    target_model is X1C (first variant): the Queue page counts it under X1C
    and its Resume acknowledges X1C printers only. Documents the shape; passes.
    """
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 4)
    item_id = await _add_item(ctx, require_previous_success=True, variants=["X1C", "P1S"], target_model="X1C")
    scheduler = PrintScheduler()

    await _run(ctx, scheduler, idle=lambda pid: pid in (4, 5), unmatched_on={5})

    reason = (await _get(ctx, item_id)).waiting_reason or ""
    assert "P1S: " in reason and "Last print failed: P1S-4" in reason, reason
