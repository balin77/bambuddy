"""Telling each Queue Job Waiting once must not swallow news."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from backend.app.models.library import LibraryFile
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _get,
    _mode,
    _run,
    _set,
    ctx,  # noqa: F401 - fixture
)


def _reasons(waiting):
    return [c.kwargs["waiting_reason"] for c in waiting.await_args_list]


async def _trash(ctx, lib_id):
    async with ctx.session_maker() as db:
        lib = (await db.execute(select(LibraryFile).where(LibraryFile.id == lib_id))).scalar_one()
        lib.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await db.commit()


@pytest.mark.asyncio
@pytest.mark.parametrize("pinned", [False, True])
async def test_two_different_trashed_files_each_told(ctx, pinned):
    """Two jobs on two different files, both trashed: two files to restore, two notices."""
    await _mode(ctx, on=False, hours=None)
    extra = {"printer_id": 1} if pinned else {}
    a = await _add_item(ctx, position=1, **extra)
    b = await _add_item(ctx, position=2, **extra)
    await _trash(ctx, (await _get(ctx, a)).library_file_id)
    await _trash(ctx, (await _get(ctx, b)).library_file_id)
    waiting = AsyncMock()
    await _run(ctx, PrintScheduler(), waiting=waiting)
    assert len(_reasons(waiting)) == 2, _reasons(waiting)


@pytest.mark.asyncio
async def test_new_job_in_front_with_different_reason_than_earlier_job_is_told(ctx):
    """Prefill keeps the earlier job's reason; a different ask for a new job is still told."""
    await _mode(ctx, on=False, hours=None)
    await _add_item(ctx, printer_id=1, position=5)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    off = lambda pid: pid != 1  # noqa: E731
    await _run(ctx, scheduler, connected=off, waiting=waiting)
    assert len(_reasons(waiting)) == 1
    # A new job for X1C-2, which is off as well: news for another printer.
    await _add_item(ctx, printer_id=2, position=1)
    off2 = lambda pid: pid not in (1, 2)  # noqa: E731
    await _run(ctx, scheduler, connected=off2, waiting=waiting)
    assert len(_reasons(waiting)) == 2, _reasons(waiting)


@pytest.mark.asyncio
async def test_offline_then_plate_wait_is_told(ctx):
    """Pre-existing (was_asking): a pinned printer told "Offline, no Auto On" comes
    back by itself with a plate to confirm. Nobody is told about the plate.

    Expected to FAIL on the current code: documents a lost notification that the
    new pre-fill also spreads to jobs queued in front later.
    """
    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    await _add_item(ctx, printer_id=1, position=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    off = lambda pid: pid != 1  # noqa: E731
    await _run(ctx, scheduler, connected=off, waiting=waiting)
    assert len(_reasons(waiting)) == 1
    plate = patch(
        "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
        MagicMock(side_effect=lambda pid: pid == 1),
    )
    await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: pid != 1, extra_patches=(plate,))
    reasons = _reasons(waiting)
    rows = [r async for r in _rows(ctx)]
    assert any((x or "").startswith("Waiting for plate confirmation") for x in rows), rows
    assert any("plate" in r.lower() for r in reasons), reasons


async def _rows(ctx):
    from backend.app.models.print_queue import PrintQueueItem

    async with ctx.session_maker() as db:
        for item in (await db.execute(select(PrintQueueItem))).scalars():
            yield item.waiting_reason
