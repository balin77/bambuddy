"""A bound model job whose printer failed and then went off, or waits for its
plate, goes back to its model: no Offline or plate notice for that printer,
no power-on of it, and one assigned notice when it lands elsewhere.
"""

from datetime import datetime, timezone

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _dispatched,
    _get,
    _mode,
    _run,
    ctx,
)


async def _fail_last_on(ctx, printer_id):
    async with ctx.session_maker() as db:
        db.add(
            PrintQueueItem(status="failed", position=0, printer_id=printer_id, completed_at=datetime.now(timezone.utc))
        )
        await db.commit()


@pytest.mark.asyncio
async def test_bound_job_on_switched_off_failed_printer_goes_back_to_model(ctx):
    """X1C-1 failed its last print and was switched off; X1C-2 is free and fine.

    The bound job (Print anyway / staged-then-started) should go to X1C-2 like an
    unbound one (the matcher passes an offline failed printer over since 22e381735),
    not wait for and announce "Offline, no Auto On smart plug: X1C-1".
    """
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 1)
    item_id = await _add_item(
        ctx, target_model="X1C", printer_id=1, require_previous_success=True, skip_filament_check=True
    )
    scheduler = PrintScheduler()
    results = []
    for _ in range(2):
        results.append(await _run(ctx, scheduler, idle=lambda pid: pid == 2, connected=lambda pid: pid != 1))
    item = await _get(ctx, item_id)
    told = [c.kwargs.get("waiting_reason") for r in results for c in r.waiting.await_args_list]
    sent = [i for r in results for i in _dispatched(r)]
    assert not told and (sent or item.printer_id != 1), (item.printer_id, item.waiting_reason, told, sent)


@pytest.mark.asyncio
async def test_released_job_dispatched_elsewhere_gets_assigned_notice(ctx):
    """Online failed X1C-1: released, then dispatched to X1C-2 with a 'job assigned' notice."""
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 1)
    item_id = await _add_item(
        ctx, target_model="X1C", printer_id=1, require_previous_success=True, skip_filament_check=True
    )
    scheduler = PrintScheduler()
    results = [await _run(ctx, scheduler, idle=lambda pid: pid in (1, 2)) for _ in range(2)]
    item = await _get(ctx, item_id)
    assigned = [c.kwargs.get("printer_id") for r in results for c in r.assigned.await_args_list]
    waiting = [c.kwargs.get("waiting_reason") for r in results for c in r.waiting.await_args_list]
    assert item.status != "skipped"
    assert assigned == [2], (assigned, waiting, item.printer_id, item.waiting_reason)
    assert not waiting, waiting


@pytest.mark.asyncio
async def test_bound_job_waits_for_failed_printers_plate_instead_of_model(ctx):
    """'Require plate clear' on: a failed print raises the plate gate on X1C-1.

    The bound job is told "Waiting for plate confirmation: X1C-1" and stays on X1C-1,
    although it will be released from there as soon as the plate is cleared, and
    X1C-2 is free and fine meanwhile.
    """
    from unittest.mock import MagicMock, patch

    from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _set

    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    await _fail_last_on(ctx, 1)
    item_id = await _add_item(
        ctx, target_model="X1C", printer_id=1, require_previous_success=True, skip_filament_check=True
    )
    scheduler = PrintScheduler()
    plate = patch(
        "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
        MagicMock(side_effect=lambda pid: pid == 1),
    )

    def idle(pid, *a, **k):
        # X1C-1 is idle but for its plate.
        return pid == 2 or (pid == 1 and k.get("ignore_plate_clear"))

    results = []
    for _ in range(2):
        results.append(
            await _run(
                ctx,
                scheduler,
                extra_patches=(plate, patch.object(scheduler, "_is_printer_idle", MagicMock(side_effect=idle))),
            )
        )
    item = await _get(ctx, item_id)
    told = [c.kwargs.get("waiting_reason") for r in results for c in r.waiting.await_args_list]
    sent = [i for r in results for i in _dispatched(r)]
    assert not told and (sent or item.printer_id != 1), (item.printer_id, item.waiting_reason, told, sent)


@pytest.mark.asyncio
async def test_bound_job_powers_on_failed_printer_via_auto_on_plug(ctx):
    """X1C-1 failed and was switched off by its Auto Off plug (Auto On too); X1C-2 is free.

    The bound job switches X1C-1 back on (only to be released from it a pass later)
    instead of going to X1C-2.
    """
    from types import SimpleNamespace
    from unittest.mock import AsyncMock, patch

    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 1)
    item_id = await _add_item(
        ctx, target_model="X1C", printer_id=1, require_previous_success=True, skip_filament_check=True
    )
    scheduler = PrintScheduler()
    plug = SimpleNamespace(
        id=7, name="plug-1", auto_on=True, enabled=True, printer_id=1, ha_entity_id=None, controls_printer_power=True
    )
    power = AsyncMock(return_value=False)
    await _run(
        ctx,
        scheduler,
        idle=lambda pid: pid == 2,
        connected=lambda pid: pid != 1,
        extra_patches=(
            patch.object(
                scheduler, "_get_smart_plugs", AsyncMock(side_effect=lambda db, pid: [plug] if pid == 1 else [])
            ),
            patch.object(scheduler, "_power_on_and_wait", power),
        ),
    )
    item = await _get(ctx, item_id)
    assert not power.await_count, (power.await_args_list, item.printer_id, item.waiting_reason)
