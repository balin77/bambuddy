"""An "Any <model>" job's file trashed a second time while its printers are off.

Evening: the printers are switched off, the job is told "Offline". The operator
trashes the file (told), restores it (the offline ask, told before, stays quiet),
and trashes it again: that is told again.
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
from backend.tests.unit.test_scheduler_told_asks_model_and_edit import _trash, _trashed


@pytest.mark.asyncio
@pytest.mark.parametrize("mode_on", [False, True])
async def test_model_job_trashed_again_while_printers_off_is_told_again(ctx, mode_on):
    await _mode(ctx, on=mode_on, hours="48" if mode_on else None)
    job = await _add_item(ctx)  # Any X1C
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    off = lambda pid: False  # noqa: E731
    await _run(ctx, scheduler, waiting=waiting, connected=off)
    assert "Offline" in (await _get(ctx, job)).waiting_reason
    await _trash(ctx, job, True)
    await _run(ctx, scheduler, waiting=waiting, connected=off)
    assert len(_trashed(waiting)) == 1
    await _trash(ctx, job, False)
    for _ in range(3):
        await _run(ctx, scheduler, waiting=waiting, connected=off)
    assert "Offline" in (await _get(ctx, job)).waiting_reason
    await _trash(ctx, job, True)
    await _run(ctx, scheduler, waiting=waiting, connected=off)
    assert (await _get(ctx, job)).waiting_reason == _SOURCE_TRASHED_REASON
    assert len(_trashed(waiting)) == 2, (
        f"second trash never told: {[c.kwargs['waiting_reason'] for c in waiting.await_args_list]}"
    )
