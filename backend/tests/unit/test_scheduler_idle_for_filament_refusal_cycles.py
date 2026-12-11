""" "Printer idle: waiting for filament" is told once over refused-upload cycles (#3725).

"Any X1C" forcing pink, loaded filament first on; X1C-2 is idle with a short pink
spool (stands idle for filament), X1C-1 has the pink but refuses every upload.
Each time X1C-1's backoff ends the job is matched there; until the upload is
through X1C-2's standstill is not over, and after the refusal it is not
announced again. Nothing changed at X1C-2 in between.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from backend.tests.unit.test_scheduler_busy_short_spool import _short_filaments, _trays
from backend.tests.unit.test_scheduler_model_notice_matrix import _setup, ctx  # noqa: F401
from backend.tests.unit.test_scheduler_short_spool_notice_matrix import _pink

IDLE = "backend.app.services.notification_service.notification_service.on_printer_idle_for_filament"


@pytest.mark.asyncio
async def test_idle_for_filament_not_retold_each_refusal(ctx):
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
    for _ in range(4):
        f.idle = {1, 2}
        await f.pass_(1)  # matched to X1C-1
        await f.refuse(1)
        f.idle = {2}
        # X1C-1 out for its backoff (5, 10, 20, 40 min); X1C-2 stands idle as before.
        for _ in range(int((f.scheduler._upload_backoff[1] - f.clock.now) // 30) + 1):
            f.idle = {2}
            await f.pass_(1)
    assert idle_told.await_count == 1, f"idle told {idle_told.await_count}x\n{f.dump()}"
