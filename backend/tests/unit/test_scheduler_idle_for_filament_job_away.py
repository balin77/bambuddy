"""Idle-for-filament while one of a printer's jobs is on its way elsewhere (#3725)."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select

from backend.app.models.print_queue import PrintQueueItem
from backend.tests.unit.test_scheduler_busy_short_spool import _short_filaments, _trays
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _BROWN, _add_item
from backend.tests.unit.test_scheduler_model_notice_matrix import _setup, ctx  # noqa: F401
from backend.tests.unit.test_scheduler_short_spool_notice_matrix import _pink

IDLE = "backend.app.services.notification_service.notification_service.on_printer_idle_for_filament"
_GREEN = [{"slot_id": 1, "type": "PETG", "color": "Green"}]


def _names(idle_told):
    return "; ".join(str([j.name for j in c.args[2]]) for c in idle_told.await_args_list)


async def _farm(ctx, third=None):
    f = await _setup(ctx, "on48", None, 1)
    await _pink(f)
    pinned = await _add_item(ctx, printer_id=2, position=2, age_hours=1)
    idle_told = AsyncMock()
    base = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)
    green: set[int] = set()

    async def unmatched_requirements(db, item, printer_id, mapping):
        if item.id == pinned:
            return list(_BROWN)
        if item.id in green:
            return list(_GREEN)
        return []

    f.more = (
        _trays(),
        _short_filaments(),
        patch(IDLE, idle_told),
        patch.object(f.scheduler, "_unmatched_requirements", AsyncMock(side_effect=unmatched_requirements)),
    )
    f.short = {2}
    f.unmatched = {3}
    f.on = {1, 2, 3}
    f.scheduler._idle_watch.clock = lambda: base + timedelta(seconds=f.clock.now)
    return f, idle_told, green, pinned


@pytest.mark.asyncio
async def test_third_filament_while_job_away_then_refused_not_retold(ctx):
    """Pink (away) + brown told; green job arrives while pink is in flight; refusal hands pink back."""
    f, idle_told, green, _ = await _farm(ctx)
    f.idle = {2}
    await f.pass_(12)
    assert idle_told.await_count == 1, f.dump()
    f.idle = {1, 2}
    await f.pass_(1)  # pink matched to X1C-1
    f.scheduler._inflight[f.jobs[0]] = (MagicMock(), 1)
    gid = await _add_item(ctx, printer_id=2, position=3, age_hours=1)
    green.add(gid)
    f.idle = {2}
    await f.pass_(1, step=5.0)  # green new at X1C-2: told (standstill is long)
    assert idle_told.await_count == 2, _names(idle_told)
    f.scheduler._inflight.pop(f.jobs[0], None)
    await f.refuse(1)
    for _ in range(4):
        f.idle = {2}
        await f.pass_(1)
    # Pink was told in the first notice and nothing changed for it at X1C-2.
    assert idle_told.await_count == 2, _names(idle_told)


@pytest.mark.asyncio
async def test_away_job_prints_then_new_pink_job_is_told(ctx):
    """Pink job sent away really prints; a new pink job later waits at X1C-2: it is told."""
    f, idle_told, _, _ = await _farm(ctx)
    f.idle = {2}
    await f.pass_(12)
    assert idle_told.await_count == 1
    f.idle = {1, 2}
    await f.pass_(1)
    f.scheduler._inflight[f.jobs[0]] = (MagicMock(), 1)
    f.idle = {2}
    await f.pass_(1, step=5.0)
    # Upload through: the job prints on X1C-1.
    f.scheduler._inflight.pop(f.jobs[0], None)
    async with f.ctx.session_maker() as db:
        it = (await db.execute(select(PrintQueueItem).where(PrintQueueItem.id == f.jobs[0]))).scalar_one()
        it.status = "printing"
        it.printer_id = 1
        await db.commit()
    await f.pass_(2)
    new = await _add_item(ctx, position=4, age_hours=1)
    f.jobs.insert(0, new)
    await _pink(f)
    f.unmatched = {3}
    await f.pass_(12)
    assert idle_told.await_count == 2, _names(idle_told)


@pytest.mark.asyncio
async def test_restart_while_job_away_not_retold(ctx):
    """Restart while pink is in flight (upload lost, job pending again): nothing new at X1C-2."""
    f, idle_told, _, pinned = await _farm(ctx)
    f.idle = {2}
    await f.pass_(12)
    assert idle_told.await_count == 1
    f.idle = {1, 2}
    await f.pass_(1)
    f.scheduler._inflight[f.jobs[0]] = (MagicMock(), 1)
    f.idle = {2}
    await f.pass_(1, step=5.0)
    old = f.scheduler
    f.restart()
    f.scheduler._idle_watch.clock = old._idle_watch.clock

    async def unmatched_requirements(db, item, printer_id, mapping):
        return list(_BROWN) if item.id == pinned else []

    f.more = (
        _trays(),
        _short_filaments(),
        patch(IDLE, idle_told),
        patch.object(f.scheduler, "_unmatched_requirements", AsyncMock(side_effect=unmatched_requirements)),
    )
    f.idle = {2}
    await f.pass_(14)
    assert idle_told.await_count == 1, _names(idle_told)
