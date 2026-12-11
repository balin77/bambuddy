"""The "Last print failed: " clause beside other reasons, and the retell logic.

X1C-2's last print failed; the job requires a previous success.
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import (
    MODEL_GATE_WAIT_REASON,
    PrintScheduler,
    _wait_ask_kinds,
)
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


def test_gate_reason_and_failed_clause_are_one_kind():
    # The same ask (X1C-2 failed, Resume it) under two wordings.
    assert _wait_ask_kinds(MODEL_GATE_WAIT_REASON) & _wait_ask_kinds("Last print failed: X1C-2"), (
        _wait_ask_kinds(MODEL_GATE_WAIT_REASON),
        _wait_ask_kinds("Last print failed: X1C-2"),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("filament_first", [True, False])
async def test_flip_to_gate_reason_does_not_retell_failed_print(ctx, filament_first):
    """Told "... | Last print failed: X1C-2"; minutes later X1C-1/3 start other
    jobs and the reason becomes the gate sentence: nothing new to do."""
    await _mode(ctx, on=filament_first)
    await _failed_on_2(ctx)
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    reasons = []
    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        if filament_first:
            await _run(ctx, scheduler, short={1, 3}, waiting=waiting)
        else:
            await _run(ctx, scheduler, unmatched_on={1, 3}, waiting=waiting)
        reasons.append((await _get(ctx, item_id)).waiting_reason)
        told_first = waiting.call_count
        await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: pid == 2)
        reasons.append((await _get(ctx, item_id)).waiting_reason)
    calls = [c.kwargs.get("waiting_reason") for c in waiting.call_args_list]
    assert "Last print failed: X1C-2" in (reasons[0] or ""), reasons
    assert reasons[1] == MODEL_GATE_WAIT_REASON, reasons
    assert waiting.call_count == told_first, (reasons, calls)


@pytest.mark.asyncio
async def test_gate_sentence_keeps_plate_changer_empty(ctx):
    """X1C-1's plate changer is empty, X1C-2 failed and lacks the colour, X1C-3 prints.
    The reason must still ask for the plate changer refill."""
    await _mode(ctx, on=False)
    await _failed_on_2(ctx)
    item_id = await _add_item(ctx, require_previous_success=True)
    from backend.app.models.printer import Printer

    async with ctx.session_maker() as db:
        printer = await db.get(Printer, 1)
        printer.plate_capacity = 5
        printer.plates_remaining = 0
        await db.commit()
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    await _run(ctx, scheduler, unmatched_on={2}, waiting=waiting, idle=lambda pid: pid in (1, 2))
    reason = (await _get(ctx, item_id)).waiting_reason
    calls = [c.kwargs.get("waiting_reason") for c in waiting.call_args_list]
    assert "Plate changer empty" in (reason or ""), (reason, calls)


@pytest.mark.asyncio
async def test_offline_printers_are_not_called_failed(ctx):
    """X1C-1/X1C-3 offline, X1C-2 offline too and its last print failed. The job waits
    for printers that are off, not only for X1C-2's failed print."""
    await _mode(ctx, on=False)
    await _failed_on_2(ctx)
    item_id = await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()
    await _run(ctx, scheduler, connected=lambda pid: False, idle=lambda pid: False)
    reason = (await _get(ctx, item_id)).waiting_reason
    assert reason != MODEL_GATE_WAIT_REASON, reason


@pytest.mark.asyncio
async def test_failed_short_printer_not_idle_for_filament(ctx):
    """X1C-2 idle, short and its last print failed: not a printer idle for filament."""
    await _mode(ctx, on=True)
    await _failed_on_2(ctx)
    await _add_item(ctx, require_previous_success=True)
    scheduler = PrintScheduler()
    with patch.object(scheduler, "_short_filaments_on", AsyncMock(return_value=[PLA])):
        await _run(ctx, scheduler, short={2}, idle=lambda pid: pid == 2)
    assert 2 not in scheduler._pass_filament_blocks, scheduler._pass_filament_blocks
    assert 2 not in scheduler._idle_watch.entries, scheduler._idle_watch.entries
