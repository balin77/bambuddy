"""A forgotten job's hold can be rebuilt or carried again by the next pass (#3615)."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import TodoFilament

RED = TodoFilament("PLA", "#FF0000", "Red")


def _staged():
    return MagicMock(
        id=41,
        printer_id=8,
        target_model=None,
        filament_short=True,
        filament_overrides=None,
        waiting_reason="x",
        notes="a",
    )


def _scheduler():
    scheduler = PrintScheduler()
    scheduler._staged_hold_filaments = AsyncMock(return_value=[RED])
    return scheduler


async def _staged_branch(scheduler, item):
    # What the manual_start branch of _check_queue_pass does for this job.
    if not scheduler._carry_filament_hold(item, None):
        await scheduler._rebuild_filament_hold(MagicMock(), item, "")
    return False


@pytest.mark.asyncio
async def test_a_rebuilt_hold_returns_after_the_job_is_forgotten():
    scheduler = _scheduler()
    item = _staged()

    async def branch():
        return await _staged_branch(scheduler, item)

    with patch.object(scheduler, "_check_queue_pass", branch):
        await scheduler.check_queue()  # pass 1: rebuilt, e.g. after a restart
        assert 41 in scheduler.filament_holds_snapshot()
        scheduler.forget_job(41)
        assert not any(key[0] == 41 for key in scheduler._rebuild_tried)
        await scheduler.check_queue()  # pass 2: nothing to carry, rebuilt again
        assert 41 in scheduler.filament_holds_snapshot()


@pytest.mark.asyncio
async def test_a_staged_job_edited_twice_keeps_its_hold():
    scheduler = _scheduler()
    item = _staged()

    async def branch():
        return await _staged_branch(scheduler, item)

    with patch.object(scheduler, "_check_queue_pass", branch):
        await scheduler.check_queue()
        await scheduler.check_queue()  # carried
        scheduler.forget_job(41)
        await scheduler.check_queue()
        assert 41 in scheduler.filament_holds_snapshot()
        scheduler.forget_job(41)
        await scheduler.check_queue()
        assert 41 in scheduler.filament_holds_snapshot()


@pytest.mark.asyncio
async def test_a_forget_during_a_pass_clears_what_that_pass_marked():
    scheduler = _scheduler()
    item = _staged()

    async def branch():
        await _staged_branch(scheduler, item)
        scheduler.forget_job(41)  # the job is edited while the pass runs
        scheduler._rebuild_tried.add((41, "x", True, None, 8))
        scheduler._carry_checked[41] = "sig"
        scheduler._carry_checked_seen.add(41)
        return False

    with patch.object(scheduler, "_check_queue_pass", branch):
        await scheduler.check_queue()
    assert 41 not in scheduler.filament_holds_snapshot()
    assert not any(key[0] == 41 for key in scheduler._rebuild_tried)
    assert 41 not in scheduler._carry_checked
