"""Print anyway without a printer for a job with printer alternatives beside a kept printer."""

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from backend.app.api.routes import print_queue as pq
from backend.app.core.printer_scope import PrinterScope
from backend.app.services import print_scheduler as ps
from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import TodoJob, build_todo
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


async def _pass(ctx, scheduler, j, k):
    return await _run(
        ctx, scheduler, short={k: TWO, j: TWO}, idle=lambda p: p != 3, extra_patches=_patches(scheduler, TWO)
    )


@pytest.mark.asyncio
async def test_variant_job_behind_the_kept_job_is_offered_and_safe(ctx):
    """K (priority) ahead of #671 job J; X1C-1 kept for K. K re-reserves X1C-1 before J
    is looked at, so J started unbound goes to X1C-2: Print anyway is safe, yet hidden."""
    await _mode(ctx)
    k = await _add_item(ctx, position=1, age_hours=49)
    j = await _add_item(ctx, position=2, age_hours=1, variants=["X1C"])
    scheduler = PrintScheduler()
    for _ in range(2):
        await _pass(ctx, scheduler, j, k)
    assert scheduler.reserved_for_snapshot() == {1: k}
    todo = _todo(
        scheduler,
        [
            TodoJob(k, "K", frozenset(NAMES), None, "x1c", "X1C", False, True),
            TodoJob(j, "J", frozenset(NAMES), None, "x1c", "X1C", False, True, pinnable=False),
        ],
    )
    offered = any(jb["short_only"] and jb["can_start"] for jb in _listed(todo, j))

    # What an unbound start does: J lands on X1C-2, X1C-1 stays kept for K.
    await _start(ctx, scheduler, j)
    result = await _pass(ctx, scheduler, j, k)
    assert _dispatched(result) == [j]
    assert (await _get(ctx, j)).printer_id == 2
    assert scheduler.reserved_for_snapshot().get(1) == k
    assert offered, _listed(todo, j)


@pytest.mark.asyncio
async def test_caller_who_cannot_see_the_kept_printer_gets_no_unbound_offer(ctx):
    """J ahead of K, X1C-1 kept for K, read through the route by a caller whose
    printers are X1C-2 and X1C-3 only: J would take X1C-1, so it is not offered."""
    await _mode(ctx)
    j = await _add_item(ctx, position=1, age_hours=1, variants=["X1C"])
    k = await _add_item(ctx, position=2, age_hours=49)
    scheduler = PrintScheduler()
    for _ in range(2):
        await _pass(ctx, scheduler, j, k)
    assert scheduler.reserved_for_snapshot() == {1: k}
    async with ctx.session_maker() as db:
        with patch.object(ps, "scheduler", scheduler), patch.object(pq.printer_manager, "get_status", lambda pid: None):
            # A user who may start everyone's jobs, limited to X1C-2 and X1C-3.
            user = SimpleNamespace(id=99, is_admin=False, has_permission=lambda perm: True)
            todo = await pq.queue_todo(
                db=db,
                auth_result=(user, True),
                printer_scope=PrinterScope(frozenset({2, 3})),
                actor=user,
            )
    todo = todo if isinstance(todo, dict) else todo.model_dump()
    listed = _listed(todo, j)
    assert listed, todo
    assert not any(jb["short_only"] and jb["can_start"] for jb in listed), listed
