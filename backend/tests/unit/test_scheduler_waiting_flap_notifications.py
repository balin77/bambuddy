"""A model job's out-of-stock and waiting notices are told once over busy/idle flaps of its printers."""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import _NO_STOCK_SUFFIX, PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _set, ctx  # noqa: F401
from backend.tests.unit.test_scheduler_model_filament_short_3137 import (
    _add_item,
    _get_item,
    _run,
    queue_db,  # noqa: F401 - fixture
)
from backend.tests.unit.test_scheduler_out_of_stock_3590 import (
    FORCED,
    MISSING,
    NOTIFY,
    _entries,
    _sched,
    _set_on,
)

WAITING = "backend.app.services.notification_service.notification_service.on_queue_job_waiting"


def _pairs_except(has_colour: set[int]):
    """The forced colour is loaded on ``has_colour`` printers, missing elsewhere."""

    def pairs(printer_id, overrides, raw=None, **_kwargs):
        return [] if printer_id in has_colour else [(MISSING[0], FORCED[0])]

    return MagicMock(side_effect=pairs)


async def _pass(ctx, scheduler, idle):
    await _set_on(ctx)
    with (
        patch.object(scheduler, "_missing_force_color_pairs", _pairs_except({1})),
        _entries((0, 0.0)),
        patch(NOTIFY, AsyncMock()) as notify,
    ):
        await _run(ctx, scheduler, short=set(), launched=MagicMock(), idle=idle)
    return notify.await_count, 0


@pytest.mark.asyncio
@pytest.mark.parametrize("filament_first", [False, True])
async def test_out_of_stock_told_once_when_the_idle_printer_flaps(queue_db, filament_first):
    """X1C-1 has the colour and prints all along; X1C-2 lacks it and prints another job, then stands idle."""
    await _set(queue_db, "queue_loaded_filament_first", "true" if filament_first else "false")
    await _set(queue_db, "queue_max_wait_hours", "None")
    item_id = await _add_item(queue_db, filament_overrides=json.dumps(FORCED))
    scheduler = _sched()
    stock_fired, reasons = [], []
    for idle2 in (True, False, True, False, True):
        n, _w = await _pass(queue_db, scheduler, lambda pid, idle2=idle2: pid == 2 and idle2)
        stock_fired.append(n)
        reasons.append((await _get_item(queue_db, item_id)).waiting_reason)
    print(reasons, stock_fired)
    assert _NO_STOCK_SUFFIX in reasons[-1]
    assert sum(stock_fired) == 1, (stock_fired, reasons)


@pytest.mark.asyncio
@pytest.mark.parametrize("filament_first", [False, True])
async def test_job_waiting_told_once_when_the_idle_printer_flaps(ctx, filament_first):
    """Same flap without stock hints: the "Queue Job Waiting" notice for the missing colour."""
    from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _add_item as add3587, _run as run3587

    await _set(ctx, "queue_loaded_filament_first", "true" if filament_first else "false")
    await _set(ctx, "queue_max_wait_hours", "None")
    await add3587(ctx, filament_overrides=json.dumps(FORCED))
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    told = []
    for idle2 in (True, False, True, False, True):
        before = waiting.await_count
        await run3587(
            ctx,
            scheduler,
            waiting=waiting,
            idle=lambda pid, idle2=idle2: pid == 2 and idle2,
            extra_patches=[patch.object(scheduler, "_missing_force_color_pairs", _pairs_except({1}))],
        )
        told.append(waiting.await_count - before)
    assert sum(told) == 1, told
