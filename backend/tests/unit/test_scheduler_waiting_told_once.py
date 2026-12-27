"""Queue Job Waiting over many scheduler passes: told once per thing to do."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_busy_short_spool import _deficit_for, _mapping
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _get,
    _mode,
    _run,
    _set,
    ctx,  # noqa: F401 - fixture
)
from backend.tests.unit.test_scheduler_out_of_stock_3590 import FORCED, MISSING


def _pairs_except(has_colour: set[int]):
    def pairs(printer_id, overrides, raw=None, **_kwargs):
        return [] if printer_id in has_colour else [(MISSING[0], FORCED[0])]

    return MagicMock(side_effect=pairs)


@pytest.mark.asyncio
async def test_model_job_two_printers_lacking_colour_alternate(ctx):
    """X1C-1 has the forced colour and prints all day. X1C-2 and X1C-3 lack it and
    take turns standing idle between their own jobs. Nothing changes for the user:
    the same colour is missing the whole time. Without loaded filament first."""
    await _set(ctx, "queue_loaded_filament_first", "false")
    await _set(ctx, "queue_max_wait_hours", "None")
    item_id = await _add_item(ctx, filament_overrides=json.dumps(FORCED))
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    told, reasons = [], []
    # which of 2/3 is idle in each pass; None = both printing
    for idle_one in (2, None, 3, None, 2, None, 3, None, 2):
        before = waiting.await_count
        await _run(
            ctx,
            scheduler,
            waiting=waiting,
            idle=lambda pid, i=idle_one: pid == i,
            extra_patches=[patch.object(scheduler, "_missing_force_color_pairs", _pairs_except({1}))],
        )
        told.append(waiting.await_count - before)
        reasons.append((await _get(ctx, item_id)).waiting_reason)
    assert sum(told) == 1, (told, reasons)


def _plate_on(pids):
    return patch(
        "backend.app.services.print_scheduler._plate_clear_holds",
        MagicMock(side_effect=lambda pid, req: pid in pids),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("short", [False, True])
async def test_pinned_busy_then_offline_without_plug_is_told(ctx, short):
    """A pinned job on a printing X1C-1; then X1C-1 drops offline with no Auto On plug.
    "Offline, no Auto On smart plug" is the entry the user must act on and is told
    after a plain "Busy", and after a busy printer's short spool too."""
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    deficit = _deficit_for({item_id} if short else set())
    for _ in range(2):
        await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False, extra_patches=[deficit, _mapping()])
    first = waiting.await_count
    busy_reason = (await _get(ctx, item_id)).waiting_reason
    for _ in range(2):
        await _run(
            ctx,
            scheduler,
            waiting=waiting,
            idle=lambda pid: False,
            connected=lambda pid: pid != 1,
            extra_patches=[deficit, _mapping()],
        )
    reason = (await _get(ctx, item_id)).waiting_reason
    assert reason == "Offline, no Auto On smart plug: X1C-1", reason
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list[first:]]
    assert told == ["Offline, no Auto On smart plug: X1C-1"], (busy_reason, told)


@pytest.mark.asyncio
@pytest.mark.parametrize("short", [False, True])
async def test_pinned_busy_then_plate_confirmation_is_told(ctx, short):
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    deficit = _deficit_for({item_id} if short else set())
    for _ in range(2):
        await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False, extra_patches=[deficit, _mapping()])
    first = waiting.await_count
    busy_reason = (await _get(ctx, item_id)).waiting_reason
    for _ in range(2):
        await _run(
            ctx, scheduler, waiting=waiting, idle=lambda pid: False, extra_patches=[deficit, _mapping(), _plate_on({1})]
        )
    reason = (await _get(ctx, item_id)).waiting_reason
    assert reason == "Waiting for plate confirmation: X1C-1", reason
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list[first:]]
    assert told == ["Waiting for plate confirmation: X1C-1"], (busy_reason, told)


@pytest.mark.asyncio
@pytest.mark.parametrize("filament_first", [False, True])
async def test_several_pinned_jobs_plate_confirmation_told_once_per_plate(ctx, filament_first):
    """Four jobs pinned to X1C-1 (a batch). Each print leaves a plate; one plate
    should be one "Queue Job Waiting", not one per job behind it."""
    await _mode(ctx, on=filament_first, hours="None")
    for pos in range(1, 5):
        await _add_item(ctx, printer_id=1, position=pos)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    per_plate = []
    for _ in range(2):
        await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False, extra_patches=[_mapping()])
        before = waiting.await_count
        await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False, extra_patches=[_mapping(), _plate_on({1})])
        per_plate.append(waiting.await_count - before)
    assert per_plate == [1, 1], per_plate


@pytest.mark.asyncio
@pytest.mark.parametrize(("retell_seconds", "told"), [(600, 1), (0, 2)])
async def test_model_job_offline_again_after_busy_is_told_after_a_while(ctx, retell_seconds, told):
    """Every X1C drops off with no Auto On plug (told), comes back and prints,
    then drops off again: the same ask is told again once the wait between
    two tellings has passed, not before."""
    await _set(ctx, "queue_loaded_filament_first", "false")
    await _set(ctx, "queue_max_wait_hours", "None")
    item_id = await _add_item(ctx)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    with patch("backend.app.services.print_scheduler.WAITING_RETELL_SECONDS", retell_seconds):
        for offline in (True, False, True):
            await _run(
                ctx,
                scheduler,
                waiting=waiting,
                idle=lambda pid: False,
                connected=lambda pid, off=offline: not off,
            )
    reason = (await _get(ctx, item_id)).waiting_reason
    assert reason.startswith("Offline, no Auto On smart plug:"), reason
    asked = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    assert len(asked) == told, asked
