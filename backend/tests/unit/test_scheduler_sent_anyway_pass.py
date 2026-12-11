"""Which passes drop a printer noted for a job sent there with Print anyway."""

from __future__ import annotations

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _add_item, _run, ctx  # noqa: F401

pytestmark = pytest.mark.asyncio


async def test_a_full_pass_drops_a_note_made_before_it(ctx):
    scheduler = PrintScheduler()
    other_id = await _add_item(ctx, printer_id=2)
    scheduler.note_sent_anyway(1, 999)
    await _run(ctx, scheduler)
    assert scheduler._sent_anyway == {}
    assert 1 not in scheduler.taken_printers_snapshot(other_id)


async def test_an_empty_queue_pass_drops_the_note(ctx):
    """The noted job was deleted and nothing else is pending: the pass drops the note."""
    scheduler = PrintScheduler()
    scheduler.note_sent_anyway(1, 999)
    for _ in range(3):
        await _run(ctx, scheduler)
    assert 1 not in scheduler.taken_printers_snapshot()
