"""A job that never saw its printer print must not keep old asks that silence other jobs.

X is told its plate, then its file goes to the trash. The printer prints
another job meanwhile, so X never reads "Busy" and keeps its told plate ask.
Z, pinned to the same printer, waits through that print ("Busy") and then
asks for the new plate: nobody was told that plate, but X's stale ask is
seeded into `told_for_printer` at the start of every pass and silences Z.
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select, update

from backend.app.models.library import LibraryFile
from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    _set,
    ctx,
)


def _plate(on):
    return patch(
        "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
        MagicMock(side_effect=lambda pid: on and pid == 1),
    )


async def _trash_file_of(ctx, item_id):
    async with ctx.session_maker() as db:
        lib_id = (
            await db.execute(select(PrintQueueItem.library_file_id).where(PrintQueueItem.id == item_id))
        ).scalar_one()
        await db.execute(
            update(LibraryFile).where(LibraryFile.id == lib_id).values(deleted_at=datetime.now(timezone.utc))
        )
        await db.commit()


@pytest.mark.asyncio
async def test_new_plate_for_other_job_is_told_while_first_job_sits_in_trash(ctx):
    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    x = await _add_item(ctx, printer_id=1, position=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    busy = lambda pid: pid != 1  # noqa: E731
    # 1. X is told the plate.
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(True),))
    # 2. X's file goes to the trash; the plate is cleared and the printer prints something else.
    await _trash_file_of(ctx, x)
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(False),))
    # 3. Z is queued on that printer and waits through the print.
    z = await _add_item(ctx, printer_id=1, position=2)
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(False),))
    assert (await _get(ctx, z)).waiting_reason.startswith("Busy")
    # 4. The print leaves a new plate: Z asks for it.
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(True),))
    assert (await _get(ctx, z)).waiting_reason.startswith("Waiting for plate")
    plate_told = [
        c.kwargs["waiting_reason"]
        for c in waiting.await_args_list
        if c.kwargs["waiting_reason"].startswith("Waiting for plate")
    ]
    assert len(plate_told) == 2, f"the new plate was never told: {plate_told!r}"


@pytest.mark.asyncio
async def test_plate_left_while_in_trash_is_told_after_restore_when_plate_was_told_before(ctx):
    """As test_scheduler_plate_after_restore, but X had been told an earlier plate."""
    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    x = await _add_item(ctx, printer_id=1, position=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    busy = lambda pid: pid != 1  # noqa: E731
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(True),))  # plate 1 told
    await _trash_file_of(ctx, x)
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(False),))  # cleared, prints
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(True),))  # plate 2, still trashed
    async with ctx.session_maker() as db:
        await db.execute(update(LibraryFile).values(deleted_at=None))
        await db.commit()
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(True),))
    assert (await _get(ctx, x)).waiting_reason.startswith("Waiting for plate")
    plate_told = [
        c.kwargs["waiting_reason"]
        for c in waiting.await_args_list
        if c.kwargs["waiting_reason"].startswith("Waiting for plate")
    ]
    assert len(plate_told) == 2, f"plate 2 left while in the trash was never told: {plate_told!r}"
