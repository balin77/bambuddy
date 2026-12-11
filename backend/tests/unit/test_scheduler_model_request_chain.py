"""A silent rewording of a model job's told request keeps the chain.

42d7b6701 keeps a reworded request (a printer joining or leaving the "Offline"
list) quiet and does not add it to `_told_asks`. On the next pass the prune at
the top of check_queue drops every told ask of a model job whose stored reason
is not among them, so a genuinely new request that follows (plate changer
empty, printers lacking the filament...) has no told predecessor and is never
told.
"""

from unittest.mock import AsyncMock

import pytest
from sqlalchemy import update

from backend.app.models.printer import Printer
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)


def _reasons(waiting):
    return [c.kwargs["waiting_reason"] for c in waiting.await_args_list]


@pytest.mark.asyncio
async def test_plate_changer_empty_after_silent_offline_rewording_is_told(ctx):
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)  # Any X1C (printers 1, 2, 3)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    # All off without a plug: told.
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: False)
    assert len(_reasons(waiting)) == 1
    # Printer 2 comes back and prints: reworded, quiet (42d7b6701).
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid == 2, idle=lambda pid: False)
    assert len(_reasons(waiting)) == 1
    # Printer 1 comes back idle with an empty plate changer; 3 stays off, 2 prints.
    async with ctx.session_maker() as db:
        await db.execute(update(Printer).where(Printer.id == 1).values(plate_capacity=5, plates_remaining=0))
        await db.commit()
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid in (1, 2), idle=lambda pid: pid == 1)
    reason = (await _get(ctx, job)).waiting_reason
    assert "Plate changer empty" in reason, reason
    assert any("Plate changer empty" in r for r in _reasons(waiting)), (
        f"never told: {reason!r}; told {_reasons(waiting)}"
    )


@pytest.mark.asyncio
async def test_control_plate_changer_empty_right_after_told_offline(ctx):
    """Same without the quiet pass in between: told (the commit's own case)."""
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: False)
    async with ctx.session_maker() as db:
        await db.execute(update(Printer).where(Printer.id == 1).values(plate_capacity=5, plates_remaining=0))
        await db.commit()
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid in (1, 2), idle=lambda pid: pid == 1)
    reason = (await _get(ctx, job)).waiting_reason
    assert "Plate changer empty" in reason, reason
    assert any("Plate changer empty" in r for r in _reasons(waiting)), _reasons(waiting)


@pytest.mark.asyncio
async def test_filament_wait_after_silent_offline_rewording_is_told(ctx):
    """Mode off. All off (told); printer 2 comes back printing (quiet); then all
    are back idle and none has the filament: never told."""
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: False)
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid == 2, idle=lambda pid: False)
    assert len(_reasons(waiting)) == 1
    await _run(ctx, scheduler, waiting=waiting, unmatched_on={1, 2, 3})
    reason = (await _get(ctx, job)).waiting_reason
    assert reason.startswith("Waiting for filament"), reason
    assert reason in _reasons(waiting), f"never told: {reason!r}; told {_reasons(waiting)}"
