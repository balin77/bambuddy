"""Queue Job Waiting of a pinned job after a reason that was not told, over many passes."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _get,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)


def _plate(pids):
    return patch(
        "backend.app.services.print_scheduler._plate_clear_holds",
        MagicMock(side_effect=lambda pid, *_a, **_k: pid in pids),
    )


def _door(pids):
    return patch(
        "backend.app.services.print_scheduler.ha_sensor_manager.blocked_printers",
        AsyncMock(return_value=dict.fromkeys(pids, "Enclosure Door")),
    )


def _reasons(waiting):
    return [c.kwargs.get("waiting_reason") for c in waiting.await_args_list]


@pytest.mark.asyncio
async def test_plate_after_open_door_is_told(ctx):
    """A print ends with the enclosure door open (silent interlock); the door is shut and the
    plate is still to be confirmed. The user must act: the plate wait should be told."""
    await _mode(ctx, on=False)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    # Printing.
    await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False)
    assert (await _get(ctx, item_id)).waiting_reason == "Busy: X1C-1"
    # Finished, door open: silent by design (#1148).
    await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False, extra_patches=[_plate({1}), _door({1})])
    assert (await _get(ctx, item_id)).waiting_reason == "Waiting on Enclosure Door"
    # Door shut, plate still there.
    for _ in range(3):
        await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False, extra_patches=[_plate({1})])
    assert (await _get(ctx, item_id)).waiting_reason == "Waiting for plate confirmation: X1C-1"
    assert _reasons(waiting) == ["Waiting for plate confirmation: X1C-1"]


@pytest.mark.asyncio
async def test_offline_without_plug_after_filament_wait_is_told(ctx):
    """Loaded filament first: a pinned job waits on its idle printer for a colour (quiet path),
    then the printer drops off the network and has no Auto On plug. Bambuddy will never switch
    it on; that is the entry the user has to act on (#2786)."""
    await _mode(ctx, hours="None")
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: True, deficit_items={item_id})
    first = (await _get(ctx, item_id)).waiting_reason
    assert first.startswith("Waiting for filament: ")
    told_before = waiting.await_count
    for _ in range(3):
        await _run(
            ctx,
            scheduler,
            waiting=waiting,
            idle=lambda pid: False,
            connected=lambda pid: False,
            deficit_items={item_id},
        )
    assert (await _get(ctx, item_id)).waiting_reason == "Offline, no Auto On smart plug: X1C-1"
    assert waiting.await_count == told_before + 1, _reasons(waiting)


@pytest.mark.asyncio
async def test_new_job_behind_a_plate_wait_is_not_told_again(ctx):
    """One plate to confirm is told once per printer (told_for_printer). A job queued on the
    same printer a pass later tells the same plate again."""
    await _mode(ctx, on=False)
    first = await _add_item(ctx, printer_id=1, position=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False)
    await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False, extra_patches=[_plate({1})])
    assert waiting.await_count == 1
    second = await _add_item(ctx, printer_id=1, position=2)
    for _ in range(2):
        await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False, extra_patches=[_plate({1})])
    assert (await _get(ctx, first)).waiting_reason == (await _get(ctx, second)).waiting_reason
    assert waiting.await_count == 1, _reasons(waiting)


@pytest.mark.asyncio
async def test_busy_short_then_plate_then_idle_short_then_restart(ctx):
    """Long realistic sequence for one pinned job with a short spool: told once for the spool,
    once for the plate; a new scheduler object tells nothing new."""
    from backend.tests.unit.test_scheduler_busy_short_spool import _deficit_for, _mapping

    await _mode(ctx, hours="None")
    item_id = await _add_item(ctx, printer_id=1)
    waiting = AsyncMock()
    sched = PrintScheduler()
    extra = [_deficit_for({item_id}), _mapping()]
    phases = [
        (lambda pid: False, [], "busy"),
        (lambda pid: False, [_plate({1})], "plate"),
        (lambda pid: True, [], "idle"),
        (lambda pid: False, [], "busy"),
        (lambda pid: True, [], "idle"),
    ]
    for idle, more, _name in phases:
        for _ in range(3):
            await _run(ctx, sched, waiting=waiting, idle=idle, extra_patches=[*extra, *more])
    told = _reasons(waiting)
    # One for the short spool, one for the plate.
    assert len(told) == 2, told
    sched2 = PrintScheduler()
    for idle, more, _name in phases:
        await _run(ctx, sched2, waiting=waiting, idle=idle, extra_patches=[*extra, *more])
    assert len(_reasons(waiting)) == 3, _reasons(waiting)  # the second plate is a new plate
