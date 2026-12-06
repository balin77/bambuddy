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


@pytest.mark.asyncio
async def test_a_hold_is_rebuilt_when_the_pinned_printers_slots_change_again():
    """Loaded (carried hold dropped, nothing to rebuild), then taken out again (#3615)."""
    scheduler = PrintScheduler()
    item = MagicMock(id=41, printer_id=8, target_model=None, filament_short=False, filament_overrides=None)
    item.waiting_reason = "x"
    slots = {"v": [{"global_tray_id": 0, "type": ""}]}
    missing = {"v": [RED]}
    scheduler._slot_hint_inputs = MagicMock(side_effect=lambda pid: (MagicMock(), slots["v"], set()))
    scheduler._staged_hold_filaments = AsyncMock(side_effect=lambda *a, **k: list(missing["v"]))

    async def branch():
        # The manual_start branch of _check_queue_pass: a carried hold is read again, else rebuilt.
        current = (
            await scheduler._recheck_carried_hold(MagicMock(), item, "P") if scheduler._filament_holds.get(41) else None
        )
        if not scheduler._carry_filament_hold(item, current):
            await scheduler._rebuild_filament_hold(MagicMock(), item, "P")
        return False

    with patch.object(scheduler, "_check_queue_pass", branch):
        await scheduler.check_queue()
        assert 41 in scheduler.filament_holds_snapshot()
        slots["v"] = [{"global_tray_id": 0, "type": "PLA"}]  # red is loaded
        missing["v"] = []
        await scheduler.check_queue()
        await scheduler.check_queue()  # no hold now: a rebuild finds nothing and is marked tried
        assert 41 not in scheduler.filament_holds_snapshot()
        slots["v"] = [{"global_tray_id": 0, "type": ""}]  # red is taken out again
        missing["v"] = [RED]
        await scheduler.check_queue()
        assert 41 in scheduler.filament_holds_snapshot(), "the Load entry never comes back"
