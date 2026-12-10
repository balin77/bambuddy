"""Queue Job Waiting is told once for copies of a job waiting for the same thing."""

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)


def _reasons(result):
    return [c.kwargs["waiting_reason"] for c in result.waiting.await_args_list]


@pytest.mark.asyncio
@pytest.mark.parametrize("hours", ["48", "None"])
async def test_copies_pinned_missing_colour_countdown_told_once(ctx, hours):
    """Five copies pinned to X1C-1 lacking a colour, before any maximum wait is up."""
    await _mode(ctx, hours=hours)
    ids = [await _add_item(ctx, printer_id=1, position=n) for n in range(1, 6)]
    scheduler = PrintScheduler()
    r = await _run(ctx, scheduler, unmatched_items=set(ids))
    assert len(_reasons(r)) <= 1, _reasons(r)


@pytest.mark.asyncio
async def test_copies_any_model_missing_colour_told_once(ctx):
    """Five "Any X1C" copies, all X1Cs lacking the colour."""
    await _mode(ctx)
    for n in range(1, 6):
        await _add_item(ctx, position=n)
    scheduler = PrintScheduler()
    r = await _run(ctx, scheduler, unmatched_on={1, 2, 3})
    assert len(_reasons(r)) <= 1, _reasons(r)


from datetime import datetime, timezone  # noqa: E402

from sqlalchemy import select  # noqa: E402

from backend.app.models.library import LibraryFile  # noqa: E402
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _get  # noqa: E402


async def _trash(ctx, lib_id):
    async with ctx.session_maker() as db:
        lib = (await db.execute(select(LibraryFile).where(LibraryFile.id == lib_id))).scalar_one()
        lib.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None)
        await db.commit()


@pytest.mark.asyncio
@pytest.mark.parametrize("pinned", [False, True])
async def test_trashed_file_with_copies_told_once(ctx, pinned):
    """One library file queued five times; the user trashes it: one thing to do."""
    await _mode(ctx, on=False, hours=None)
    extra = {"printer_id": 1} if pinned else {}
    first = await _add_item(ctx, position=1, **extra)
    lib_id = (await _get(ctx, first)).library_file_id
    for n in range(2, 6):
        await _add_item(ctx, position=n, library_file_id=lib_id, **extra)
    await _trash(ctx, lib_id)
    scheduler = PrintScheduler()
    r = await _run(ctx, scheduler)
    assert len(_reasons(r)) <= 1, _reasons(r)


from unittest.mock import AsyncMock, MagicMock, patch  # noqa: E402


@pytest.mark.asyncio
async def test_job_added_in_front_of_offline_printer_not_told_again(ctx):
    """X1C-1 is off with no plug; J1 told. A J0 queued in front for it is the same thing to do."""
    await _mode(ctx, on=False, hours=None)
    await _add_item(ctx, printer_id=1, position=5)
    scheduler = PrintScheduler()
    off = lambda pid: pid != 1  # noqa: E731
    waiting = AsyncMock()
    await _run(ctx, scheduler, connected=off, waiting=waiting)
    first = len(waiting.await_args_list)
    await _add_item(ctx, printer_id=1, position=1)
    await _run(ctx, scheduler, connected=off, waiting=waiting)
    assert first == 1
    assert len(waiting.await_args_list) == 1


@pytest.mark.asyncio
async def test_job_added_behind_offline_printer_not_told_again(ctx):
    await _mode(ctx, on=False, hours=None)
    await _add_item(ctx, printer_id=1, position=1)
    scheduler = PrintScheduler()
    off = lambda pid: pid != 1  # noqa: E731
    waiting = AsyncMock()
    await _run(ctx, scheduler, connected=off, waiting=waiting)
    await _add_item(ctx, printer_id=1, position=5)
    await _run(ctx, scheduler, connected=off, waiting=waiting)
    assert len(waiting.await_args_list) == 1


@pytest.mark.asyncio
async def test_copies_any_model_missing_colour_no_limit_told_once(ctx):
    """Five "Any X1C" copies, no maximum wait, every X1C lacks the colour."""
    await _mode(ctx, hours="None")
    for n in range(1, 6):
        await _add_item(ctx, position=n)
    scheduler = PrintScheduler()
    r = await _run(ctx, scheduler, unmatched_on={1, 2, 3})
    assert len(_reasons(r)) <= 1, _reasons(r)
