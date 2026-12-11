"""Notices around a model job bound to a printer and sent back to its model when that printer's last print failed."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import update

from backend.app.models.print_queue import PrintQueueItem
from backend.tests.unit.test_scheduler_busy_short_spool import _short_filaments, _trays
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _get
from backend.tests.unit.test_scheduler_model_notice_matrix import _setup, ctx  # noqa: F401
from backend.tests.unit.test_scheduler_short_spool_notice_matrix import _pink

IDLE = "backend.app.services.notification_service.notification_service.on_printer_idle_for_filament"


async def _fail_last_on(ctx, printer_id):
    async with ctx.session_maker() as db:
        db.add(
            PrintQueueItem(status="failed", position=0, printer_id=printer_id, completed_at=datetime.now(timezone.utc))
        )
        await db.commit()


async def _farm(ctx, mode="on48"):
    f = await _setup(ctx, mode, None, 1)
    await _pink(f)
    async with ctx.session_maker() as db:
        await db.execute(
            update(PrintQueueItem).where(PrintQueueItem.id.in_(f.jobs)).values(require_previous_success=True)
        )
        await db.commit()
    idle_told = AsyncMock()
    base = datetime(2026, 12, 11, 8, 0, tzinfo=timezone.utc)

    def idle(pid, *a, **k):
        # A printer waiting for its plate is idle but for the plate.
        return pid in f.idle or (pid in f.plate_wait and bool(k.get("ignore_plate_clear")))

    f.more = (
        _trays(),
        _short_filaments(),
        patch(IDLE, idle_told),
        patch.object(f.scheduler, "_is_printer_idle", MagicMock(side_effect=idle)),
    )
    f.on = {1, 2, 3}
    f.scheduler._idle_watch.clock = lambda: base + timedelta(seconds=f.clock.now)
    return f, idle_told


async def _bind(f, pid, *, staged=False):
    """Print anyway at Start while the printer prints (or a staged short hold)."""
    async with f.ctx.session_maker() as db:
        await db.execute(
            update(PrintQueueItem)
            .where(PrintQueueItem.id == f.jobs[0])
            .values(
                printer_id=pid,
                skip_filament_check=not staged,
                manual_start=staged,
                filament_short=staged,
            )
        )
        await db.commit()
    if not staged:
        f.scheduler._bound_at_start[f.jobs[0]] = pid


def _idle_printers(idle_told):
    return [c.args[0] for c in idle_told.await_args_list]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48", "onNL"])
@pytest.mark.parametrize("staged", [False, True])
async def test_released_from_failed_printer_day(ctx, mode, staged):
    """Pink job short on X1C-1; bound there; X1C-1's other print fails and waits for its plate.

    After the release: no storm, no lost ask, no idle notice for X1C-1, no waiting
    notice naming X1C-1 as a printer the job waits for.
    """
    f, idle_told = await _farm(ctx, mode)
    f.short = {1}
    f.unmatched = {2, 3}
    f.idle = {1}
    await f.pass_(14)
    told_before = len(idle_told.await_args_list)
    # X1C-1 starts another print; the job is bound to it.
    f.idle = set()
    await _bind(f, 1, staged=staged)
    await f.pass_(3)
    # That print fails; X1C-1 waits for its plate; X1C-2 is idle and lacks pink.
    await _fail_last_on(ctx, 1)
    f.plate_wait = {1}
    f.idle = {2}
    await f.pass_(16)
    item = await _get(ctx, f.jobs[0])
    storms, lost = f.analyse(mode != "off")
    after = _idle_printers(idle_told)[told_before:]
    assert item.printer_id != 1, (item.printer_id, item.waiting_reason, f.dump())
    assert not storms, "\n".join(storms) + "\n" + f.dump()
    assert not lost, "\n".join(lost) + "\n" + f.dump()
    assert 1 not in after, (after, f.dump())
    # X1C-1 cannot take the job (last print failed): it is not offered as a filament wait.
    assert "X1C-1 (needs" not in (item.waiting_reason or ""), f.dump()


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48"])
@pytest.mark.parametrize("bound", [False, True])
async def test_forced_colour_reason_names_failed_printer(ctx, mode, bound):
    """X1C-1 has pink but its last print failed (plate waits); X1C-2 is idle without pink.

    The job (forced pink) waits; what it is told should name X1C-1's failed print
    (a Resume there lets it print) next to the missing colour, not only
    "No matching material/color", which sends the user to load pink elsewhere.
    """
    f, idle_told = await _farm(ctx, mode)
    if bound:
        await _bind(f, 1)
    await _fail_last_on(ctx, 1)
    f.short = set()
    f.unmatched = {2, 3}
    f.plate_wait = {1}
    f.idle = {2}
    await f.pass_(3)
    item = await _get(ctx, f.jobs[0])
    told = [r for _, _, t in f.log for r in t]
    assert item.printer_id is None, f.dump()
    assert "Last print failed: X1C-1" in (item.waiting_reason or ""), (item.waiting_reason, told, f.dump())
