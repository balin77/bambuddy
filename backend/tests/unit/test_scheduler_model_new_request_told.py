"""An "Any <model>" job's new request after another request is told.

A reason that replaces a request told before (the file in the trash, printers
offline without a plug) asks for something new: it is told, as a pinned job's
is. A request told before is not told again when it comes back.
"""

from unittest.mock import AsyncMock

import pytest

from backend.app.services.print_scheduler import _SOURCE_TRASHED_REASON, PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)
from backend.tests.unit.test_scheduler_told_asks_model_and_edit import _trash


def _reasons(waiting):
    return [c.kwargs["waiting_reason"] for c in waiting.await_args_list]


@pytest.mark.asyncio
async def test_control_offline_alone_is_told(ctx):
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)  # Any X1C
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: False)
    reason = (await _get(ctx, job)).waiting_reason
    assert reason.startswith("Offline, no Auto On smart plug"), reason
    assert _reasons(waiting) == [reason]


@pytest.mark.asyncio
async def test_model_job_restored_while_its_printers_went_offline_is_told(ctx):
    """Trashed while the printers print (told: restore it); they go offline
    meanwhile; the file is restored. The job now waits for printers Bambuddy will
    never switch on, and nobody was told."""
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)  # Any X1C
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    await _trash(ctx, job, True)
    await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False)
    assert _reasons(waiting) == [_SOURCE_TRASHED_REASON]
    await _trash(ctx, job, False)
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: False)
    reason = (await _get(ctx, job)).waiting_reason
    assert reason.startswith("Offline, no Auto On smart plug"), reason
    assert reason in _reasons(waiting), f"never told: {reason!r}; told {_reasons(waiting)}"


@pytest.mark.asyncio
async def test_model_job_offline_then_plate_changer_empty_is_told(ctx):
    """Every X1C offline without a plug (told). One comes back with an empty
    plate changer, the rest stay off: the job now needs plates refilled, which
    was never told (the pinned branch tells it since 0e13c785d)."""
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)  # Any X1C
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: False)
    assert len(_reasons(waiting)) == 1
    from sqlalchemy import update

    from backend.app.models.printer import Printer

    async with ctx.session_maker() as db:
        await db.execute(update(Printer).where(Printer.id == 1).values(plate_capacity=5, plates_remaining=0))
        await db.commit()
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid == 1)
    reason = (await _get(ctx, job)).waiting_reason
    assert "Plate changer empty" in reason, reason
    assert any("Plate changer empty" in r for r in _reasons(waiting)), (
        f"never told: {reason!r}; told {_reasons(waiting)}"
    )


@pytest.mark.asyncio
async def test_model_job_back_from_offline_now_lacking_filament_is_told(ctx):
    """Mode off. Every X1C offline without a plug overnight (told). In the
    morning they come back, none has the job's filament: "Waiting for filament"
    is the one thing the user must do, and it is never told."""
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)  # Any X1C
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: False)
    assert len(_reasons(waiting)) == 1
    await _run(ctx, scheduler, waiting=waiting, unmatched_on={1, 2, 3})
    reason = (await _get(ctx, job)).waiting_reason
    assert reason.startswith("Waiting for filament"), reason
    assert reason in _reasons(waiting), f"never told: {reason!r}; told {_reasons(waiting)}"


@pytest.mark.asyncio
async def test_control_filament_wait_after_busy_is_told(ctx):
    """The same filament wait after the printers were busy is told (the control)."""
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False)
    await _run(ctx, scheduler, waiting=waiting, unmatched_on={1, 2, 3})
    reason = (await _get(ctx, job)).waiting_reason
    assert reason in _reasons(waiting), (reason, _reasons(waiting))
