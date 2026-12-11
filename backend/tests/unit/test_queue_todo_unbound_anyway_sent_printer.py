"""Unbound Print anyway (#671 job) beside a printer just sent another job with Print anyway."""

from unittest.mock import patch

import pytest

from backend.app.api.routes import print_queue as pq
from backend.app.core.printer_scope import PrinterScope
from backend.app.services import print_scheduler as ps
from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import TodoJob
from backend.tests.unit.test_queue_todo_folded_print_anyway_dispatch import _start
from backend.tests.unit.test_queue_todo_folded_print_anyway_shapes import NAMES, _listed, _patches, _todo
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _dispatched,
    _get,
    _mode,
    _run,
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


@pytest.mark.asyncio
async def test_unbound_anyway_after_pinned_anyway_on_same_printer(ctx):
    """J (#671, X1C, pos 1) short on X1C-1/2; S pinned to X1C-1 (pos 2) short there.

    The user presses Print anyway on S (X1C-1). Started without a printer, J
    would take X1C-1 ahead of S, which then prints unchecked on what J left: the
    list does not offer it, as the route refuses a second bound Print anyway.
    """
    await _mode(ctx)
    j = await _add_item(ctx, position=1, age_hours=1, variants=["X1C"])
    s = await _add_item(ctx, position=2, age_hours=1, printer_id=1)
    scheduler = PrintScheduler()
    for _ in range(2):
        await _pass(ctx, scheduler, j, s)
    holds = scheduler.filament_holds_snapshot()
    assert j in holds and s in holds, holds
    await _start(ctx, scheduler, s, printer_id=1)
    assert scheduler.taken_printers_snapshot() >= {1}
    async with ctx.session_maker() as db:
        with patch.object(ps, "scheduler", scheduler), patch.object(pq.printer_manager, "get_status", lambda pid: None):
            todo = await pq.queue_todo(db=db, auth_result=(None, True), printer_scope=PrinterScope(), actor=None)
    todo = todo if isinstance(todo, dict) else todo.model_dump()
    assert _listed(todo, j), todo
    offered = any(jb["short_only"] and jb["can_start"] for jb in _listed(todo, j))
    assert not offered, _listed(todo, j)
