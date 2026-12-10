"""A plate left while the job's file was in the trash is told once the file is restored."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import update

from backend.app.models.library import LibraryFile
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    _set,
    ctx,
)


async def _trashed(ctx, on):
    async with ctx.session_maker() as db:
        await db.execute(update(LibraryFile).values(deleted_at=datetime.now(timezone.utc) if on else None))
        await db.commit()


def _plate(on):
    return patch(
        "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
        MagicMock(side_effect=lambda pid: on and pid == 1),
    )


@pytest.mark.asyncio
async def test_plate_after_restore_is_told(ctx):
    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    busy = lambda pid: pid != 1  # noqa: E731
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(False),))  # Busy
    await _trashed(ctx, True)
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(False),))  # trashed
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(True),))  # print ended, still trashed
    await _trashed(ctx, False)
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(True),))
    assert (await _get(ctx, item_id)).waiting_reason.startswith("Waiting for plate")
    reasons = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    assert any(r.startswith("Waiting for plate") for r in reasons), reasons
