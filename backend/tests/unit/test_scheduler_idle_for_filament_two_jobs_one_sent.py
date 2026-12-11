"""An idle printer with two jobs, one sent elsewhere and refused, is told once (#3725).

X1C-2 stands idle for two jobs: "Any X1C" forcing pink (short at X1C-2) and a job
pinned to X1C-2 lacking brown. It is announced once for pink + brown. X1C-1 has
the pink but refuses every upload. While the pink job is on its way, X1C-2 still
qualifies (for brown); pink stays told, so when the refusal hands the pink job
back X1C-2 is not announced again. Nothing changed at X1C-2.
"""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from backend.tests.unit.test_scheduler_busy_short_spool import _short_filaments, _trays
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _BROWN, _add_item
from backend.tests.unit.test_scheduler_model_notice_matrix import _setup, ctx  # noqa: F401
from backend.tests.unit.test_scheduler_short_spool_notice_matrix import _pink

IDLE = "backend.app.services.notification_service.notification_service.on_printer_idle_for_filament"


@pytest.mark.asyncio
async def test_idle_for_filament_not_retold_when_one_of_two_jobs_is_refused(ctx):
    f = await _setup(ctx, "on48", None, 1)
    await _pink(f)
    pinned = await _add_item(ctx, printer_id=2, position=2, age_hours=1)
    idle_told = AsyncMock()
    base = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)

    async def unmatched_requirements(db, item, printer_id, mapping):
        return list(_BROWN) if item.id == pinned else []

    f.more = (
        _trays(),
        _short_filaments(),
        patch(IDLE, idle_told),
        patch.object(f.scheduler, "_unmatched_requirements", AsyncMock(side_effect=unmatched_requirements)),
    )
    f.short = {2}
    f.unmatched = {3}
    f.on = {1, 2, 3}

    def clock():
        return base + timedelta(seconds=f.clock.now)

    f.scheduler._idle_watch.clock = clock
    f.idle = {2}
    await f.pass_(12)  # six minutes: X1C-2 announced once, for pink and brown
    assert idle_told.await_count == 1, f.dump()
    for _ in range(4):
        f.idle = {1, 2}
        await f.pass_(1)  # pink job matched to X1C-1
        await f.refuse(1)
        for _ in range(int((f.scheduler._upload_backoff[1] - f.clock.now) // 30) + 1):
            f.idle = {2}
            await f.pass_(1)
    assert idle_told.await_count == 1, (
        f"idle told {idle_told.await_count}x; calls: "
        + "; ".join(str([j.name for j in c.args[2]]) for c in idle_told.await_args_list)
        + f"\n{f.dump()}"
    )
