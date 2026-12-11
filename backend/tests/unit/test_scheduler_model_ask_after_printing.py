"""A model job's told asks end when the wait really ends: asked again later, it is told.

Printer 1 asks (plate changer empty / filament), printers 2 and 3 stay off. Printer
1 is refilled and prints another job ("Busy: X1C-1 | Offline: ..." is quiet). Long
after (retell window passed), printer 1 stands idle with the same need again: that
is told, while a printer only starting to print is no news.
"""

from unittest.mock import AsyncMock

import pytest
from sqlalchemy import update

from backend.app.models.printer import Printer
from backend.app.services.print_scheduler import WAITING_RETELL_SECONDS, PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)


def _reasons(waiting):
    return [c.kwargs["waiting_reason"] for c in waiting.await_args_list]


def _age(scheduler, item_id):
    asks, at = scheduler._waiting_notified[item_id]
    scheduler._waiting_notified[item_id] = (asks, at - WAITING_RETELL_SECONDS - 1)


async def _plates(ctx, remaining):
    async with ctx.session_maker() as db:
        await db.execute(update(Printer).where(Printer.id == 1).values(plate_capacity=5, plates_remaining=remaining))
        await db.commit()


@pytest.mark.asyncio
async def test_plate_changer_empty_again_after_printing_is_told(ctx):
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    on = lambda pid: pid == 1  # noqa: E731
    await _plates(ctx, 0)
    await _run(ctx, scheduler, waiting=waiting, connected=on, idle=lambda pid: pid == 1)
    first = (await _get(ctx, job)).waiting_reason
    assert "Plate changer empty" in first and "Offline" in first, first
    assert len(_reasons(waiting)) == 1
    # Refilled, printer 1 prints something else for hours.
    await _plates(ctx, 5)
    for _ in range(3):
        await _run(ctx, scheduler, waiting=waiting, connected=on, idle=lambda pid: False)
    assert (await _get(ctx, job)).waiting_reason.startswith("Busy: X1C-1 | Offline")
    _age(scheduler, job)
    # Its plate changer runs empty again.
    await _plates(ctx, 0)
    await _run(ctx, scheduler, waiting=waiting, connected=on, idle=lambda pid: pid == 1)
    assert (await _get(ctx, job)).waiting_reason == first
    assert len(_reasons(waiting)) == 2, f"second empty plate changer never told: {_reasons(waiting)}"


@pytest.mark.asyncio
async def test_filament_again_after_printing_is_told(ctx):
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    on = lambda pid: pid == 1  # noqa: E731
    await _run(ctx, scheduler, waiting=waiting, connected=on, unmatched_on={1})
    first = (await _get(ctx, job)).waiting_reason
    assert _reasons(waiting) == [first]
    for _ in range(3):
        await _run(ctx, scheduler, waiting=waiting, connected=on, idle=lambda pid: False)
    _age(scheduler, job)
    await _run(ctx, scheduler, waiting=waiting, connected=on, unmatched_on={1})
    assert (await _get(ctx, job)).waiting_reason == first
    assert _reasons(waiting).count(first) == 2, f"{first!r} after printing never told again: {_reasons(waiting)}"


@pytest.mark.asyncio
async def test_printer_starting_to_print_is_no_news(ctx):
    """Filament wait on X1C-1 with X1C-2/3 off (told). X1C-1 starts another job:
    "Busy: X1C-1 | Offline...: X1C-2, X1C-3" asks nothing new (the offline
    printers were told), yet a Queue Job Waiting goes out."""
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    on = lambda pid: pid == 1  # noqa: E731
    await _run(ctx, scheduler, waiting=waiting, connected=on, unmatched_on={1})
    await _run(ctx, scheduler, waiting=waiting, connected=on, idle=lambda pid: False)
    second = (await _get(ctx, job)).waiting_reason
    assert second.startswith("Busy: X1C-1 | Offline"), second
    assert len(_reasons(waiting)) == 1, f"told a busy printer as news: {_reasons(waiting)}"
