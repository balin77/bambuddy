"""A pinned job's file trashed a second time while its printer still waits."""

from unittest.mock import AsyncMock

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    _set,
    ctx,
)
from backend.tests.unit.test_scheduler_told_asks_model_and_edit import _plate, _trash, _trashed


@pytest.mark.asyncio
async def test_pinned_job_trashed_again_during_one_plate_wait_is_told_again(ctx):
    """Pinned job, printer 1 waits for its plate: trashed (told), restored, trashed again.

    The second trashing is a new user action and a new thing to undo; the model
    job gets it told again (196458699), the pinned job does not.
    """
    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    job = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    busy = lambda pid: pid != 1  # noqa: E731
    plate = (_plate(True),)
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=plate)
    await _trash(ctx, job, True)
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=plate)
    assert len(_trashed(waiting)) == 1
    await _trash(ctx, job, False)
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=plate)
    assert (await _get(ctx, job)).waiting_reason.startswith("Waiting for plate")
    await _trash(ctx, job, True)
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=plate)
    assert len(_trashed(waiting)) == 2, "the second trash of a pinned job was never told"
