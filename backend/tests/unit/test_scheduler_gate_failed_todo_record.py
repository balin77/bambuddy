"""The scheduler notes which printer's failed last print holds back which model job.

The "To do" list reads it for its "Last print failed" entry with Resume: one
entry per such printer, for the jobs it held back in the last pass.
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import TodoFilament
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _mode,
    _run,
    ctx,
)

PLA = TodoFilament("PLA", "FF0000")


async def _fail_last_print(ctx, printer_id: int) -> int:
    async with ctx.session_maker() as db:
        row = PrintQueueItem(
            status="failed", position=0, printer_id=printer_id, completed_at=datetime.now(timezone.utc)
        )
        db.add(row)
        await db.commit()
        return row.id


@pytest.mark.asyncio
async def test_failed_printer_holding_a_model_job_is_noted(ctx):
    await _mode(ctx, on=True)
    await _fail_last_print(ctx, 2)
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()

    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={1, 3})

    assert scheduler.gate_failed_snapshot() == {2: {item_id}}


@pytest.mark.asyncio
async def test_nothing_is_noted_without_the_gate(ctx):
    await _mode(ctx, on=True)
    await _fail_last_print(ctx, 2)
    await _add_item(ctx, require_previous_success=False)
    scheduler = PrintScheduler()

    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={1, 3})

    assert scheduler.gate_failed_snapshot() == {}


@pytest.mark.asyncio
async def test_the_note_goes_once_the_gate_is_cleared(ctx):
    await _mode(ctx, on=True)
    failed_id = await _fail_last_print(ctx, 2)
    await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()

    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={1, 3})
    assert set(scheduler.gate_failed_snapshot()) == {2}

    async with ctx.session_maker() as db:
        (await db.get(PrintQueueItem, failed_id)).gate_acknowledged = True
        await db.commit()
    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={1, 2, 3})

    assert scheduler.gate_failed_snapshot() == {}


@pytest.mark.asyncio
async def test_a_forgotten_job_leaves_the_note(ctx):
    await _mode(ctx, on=True)
    await _fail_last_print(ctx, 2)
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()

    async def forget_meanwhile(*_args, **_kwargs):
        scheduler.forget_job(item_id)
        return [PLA]

    with patch.object(scheduler, "_short_filaments_on", AsyncMock(side_effect=forget_meanwhile)):
        await _run(ctx, scheduler, short={1, 3})

    assert scheduler.gate_failed_snapshot() == {}


@pytest.mark.asyncio
async def test_forget_job_drops_it_from_the_note_at_once(ctx):
    await _mode(ctx, on=True)
    await _fail_last_print(ctx, 2)
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()

    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={1, 3})
    assert scheduler.gate_failed_snapshot() == {2: {item_id}}

    scheduler.forget_job(item_id)

    assert scheduler.gate_failed_snapshot() == {}


@pytest.mark.asyncio
async def test_a_resume_during_a_pass_is_not_undone_by_that_pass(ctx):
    """The pass read the failed print before Resume committed: its note for that printer is stale."""
    await _mode(ctx, on=True)
    await _fail_last_print(ctx, 2)
    await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()
    resumed = False

    async def resume_meanwhile(*_args, **_kwargs):
        nonlocal resumed
        if not resumed:
            resumed = True
            scheduler.forget_gate_failed(2)
        return [PLA]

    with patch.object(scheduler, "_short_filaments_on", AsyncMock(side_effect=resume_meanwhile)):
        await _run(ctx, scheduler, short={1, 3})

    assert scheduler.gate_failed_snapshot() == {}
