"""Told asks of jobs that never pass through a "Busy" hold_item."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import update

from backend.app.models.library import LibraryFile
from backend.app.services.print_scheduler import _SOURCE_TRASHED_REASON, PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)


async def _trash(ctx, item_id, on):
    item = await _get(ctx, item_id)
    async with ctx.session_maker() as db:
        await db.execute(
            update(LibraryFile)
            .where(LibraryFile.id == item.library_file_id)
            .values(deleted_at=datetime.now(timezone.utc) if on else None)
        )
        await db.commit()


def _trashed(waiting):
    return [c for c in waiting.await_args_list if c.kwargs["waiting_reason"] == _SOURCE_TRASHED_REASON]


@pytest.mark.asyncio
async def test_model_job_trashed_again_after_long_busy_wait_is_told_again(ctx):
    """An "any model" job told "in the trash", restored, waiting through many
    prints as "Busy" and trashed again is told the second time too.

    The model branch writes its waiting reason directly, never through hold_item,
    so its told asks end once it reads something else.
    """
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)  # Any X1C
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    busy = lambda pid: False  # noqa: E731  every printer prints
    await _trash(ctx, job, True)
    await _run(ctx, scheduler, waiting=waiting, idle=busy)
    assert len(_trashed(waiting)) == 1
    await _trash(ctx, job, False)
    for _ in range(3):  # the printers print other jobs meanwhile
        await _run(ctx, scheduler, waiting=waiting, idle=busy)
    assert (await _get(ctx, job)).waiting_reason != _SOURCE_TRASHED_REASON
    await _trash(ctx, job, True)
    await _run(ctx, scheduler, waiting=waiting, idle=busy)
    assert (await _get(ctx, job)).waiting_reason == _SOURCE_TRASHED_REASON
    assert len(_trashed(waiting)) == 2, "the second trash was never told"


def _plate(on):
    from unittest.mock import MagicMock, patch

    return patch(
        "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
        MagicMock(side_effect=lambda pid: on and pid == 1),
    )


@pytest.mark.asyncio
async def test_edit_during_offline_spell_does_not_retell_same_plate(ctx):
    """An edit (forget_job) while the printer is offline does not tell the same plate again."""
    from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _set

    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    job = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    busy = lambda pid: pid != 1  # noqa: E731
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(True),))
    await _run(
        ctx, scheduler, waiting=waiting, idle=busy, connected=lambda pid: pid != 1, extra_patches=(_plate(True),)
    )
    assert (await _get(ctx, job)).waiting_reason.startswith("Offline")
    scheduler.forget_job(job)  # e.g. the user renames it / changes its notes
    await _run(
        ctx, scheduler, waiting=waiting, idle=busy, connected=lambda pid: pid != 1, extra_patches=(_plate(True),)
    )
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(True),))
    plates = [c for c in waiting.await_args_list if c.kwargs["waiting_reason"].startswith("Waiting for plate")]
    assert len(plates) == 1, f"same plate told twice: {len(plates)}"
