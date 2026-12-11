"""An idle standstill whose only job is in flight elsewhere survives an empty pass (#3725).

X1C-2 stands idle for "Any X1C" pink (short there) and is announced once. X1C-1
has the pink but refuses every upload. Uploads take a few seconds, and the loop
runs on the fast interval while one is in flight: such a pass sees no pending
job (the in-flight one is left out) and takes the empty-queue branch. X1C-2's
standstill is kept: after the refusal it is not announced again, as nothing
changed there.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.tests.unit.test_scheduler_busy_short_spool import _short_filaments, _trays
from backend.tests.unit.test_scheduler_model_notice_matrix import _setup, ctx  # noqa: F401
from backend.tests.unit.test_scheduler_short_spool_notice_matrix import _pink

IDLE = "backend.app.services.notification_service.notification_service.on_printer_idle_for_filament"


@pytest.mark.asyncio
async def test_idle_for_filament_not_retold_after_pass_during_upload(ctx):
    f = await _setup(ctx, "on48", None, 1)
    await _pink(f)
    idle_told = AsyncMock()
    base = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)
    f.more = (_trays(), _short_filaments(), patch(IDLE, idle_told))
    f.short = {2}
    f.unmatched = {3}
    f.on = {1, 2, 3}

    def clock():
        return base + timedelta(seconds=f.clock.now)

    f.scheduler._idle_watch.clock = clock
    f.idle = {2}
    await f.pass_(12)  # six minutes: X1C-2 announced once
    assert idle_told.await_count == 1, f.dump()
    for _ in range(3):
        f.idle = {1, 2}
        await f.pass_(1)  # matched to X1C-1
        # The upload runs: one fast pass sees it in flight.
        f.scheduler._inflight[f.jobs[0]] = (MagicMock(), 1)
        f.idle = {2}
        await f.pass_(1, step=5.0)
        f.scheduler._inflight.pop(f.jobs[0], None)
        await f.refuse(1)
        for _ in range(int((f.scheduler._upload_backoff[1] - f.clock.now) // 30) + 1):
            f.idle = {2}
            await f.pass_(1)
    assert idle_told.await_count == 1, f"idle told {idle_told.await_count}x\n{f.dump(3000)}"
