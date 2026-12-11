"""With shortest-job-first on, the list reads the queue in the scheduler's order.

The scheduler, with ``queue_shortest_first`` on, walks the queue by print time
first. A job just sent with Print anyway that is queued before by position but
walked after by print time keeps its printer: the list offers no unbound Print
anyway to a shorter #671 job that would take it.
"""

from unittest.mock import patch

import pytest

from backend.app.api.routes import print_queue as pq
from backend.app.core.printer_scope import PrinterScope
from backend.app.services import print_scheduler as ps
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_queue_todo_folded_print_anyway_dispatch import _start
from backend.tests.unit.test_queue_todo_folded_print_anyway_shapes import _listed, _patches
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _dispatched,
    _get,
    _mode,
    _run,
    _set,
    ctx,  # noqa: F401 - fixture
)

TWO = {1, 2}


async def _pass(ctx, scheduler, j, s):
    return await _run(
        ctx,
        scheduler,
        short={j: TWO, s: {1}},
        deficit_items={s},
        idle=lambda p: p != 3,
        extra_patches=_patches(scheduler, TWO),
    )


async def _todo(ctx, scheduler):
    async with ctx.session_maker() as db:
        with patch.object(ps, "scheduler", scheduler), patch.object(pq.printer_manager, "get_status", lambda pid: None):
            todo = await pq.queue_todo(db=db, auth_result=(None, True), printer_scope=PrinterScope(), actor=None)
    return todo if isinstance(todo, dict) else todo.model_dump()


@pytest.mark.asyncio
async def test_sjf_unbound_anyway_takes_printer_just_sent_an_earlier_long_job(ctx):
    """S pinned to X1C-1 (pos 1, 10 h) sent with Print anyway; J (#671, pos 2, 10 min) short on X1C-1/2.

    By position S is before J, so the list offers J's unbound Print anyway. The
    scheduler walks J first (shortest first) and sends it to X1C-1, the printer
    the user just sent S to: S then prints unchecked on what J left.
    """
    await _mode(ctx)
    await _set(ctx, "queue_shortest_first", "true")
    s = await _add_item(ctx, position=1, age_hours=1, printer_id=1, print_time_seconds=36000)
    j = await _add_item(ctx, position=2, age_hours=1, variants=["X1C"], print_time_seconds=600)
    scheduler = PrintScheduler()
    for _ in range(2):
        await _pass(ctx, scheduler, j, s)
    holds = scheduler.filament_holds_snapshot()
    assert j in holds and s in holds, holds
    await _start(ctx, scheduler, s, printer_id=1)
    assert 1 in scheduler.taken_printers_snapshot()

    todo = await _todo(ctx, scheduler)
    offered = any(jb["short_only"] and jb["can_start"] for jb in _listed(todo, j))
    if offered:
        # Follow the list: Print anyway on J without a printer, then a real pass.
        await _start(ctx, scheduler, j)
        result = await _pass(ctx, scheduler, j, s)
        j_row = await _get(ctx, j)
        took_s_printer = j in _dispatched(result) and j_row.printer_id == 1
        assert not took_s_printer, (
            f"J offered unbound and dispatched to X1C-1 ahead of S just sent there; dispatched={_dispatched(result)}"
        )
