"""The queue order behind ``kept_away`` / ``kept_for`` when the caller sees only some jobs.

K (priority) is queued ahead of the #671 job J and keeps X1C-1. The pass reserves
X1C-1 for K before J is looked at, so J started without a printer is safe (it lands
on X1C-2, see test_queue_todo_unbound_anyway_kept_printer). A caller who sees all
three printers but only their own jobs (J) gets the offer too: K's place in the
queue is read although the caller does not see K. Same when K is hidden by the
printer scope (pinned to a printer the caller does not see).
"""

from types import SimpleNamespace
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
    ctx,  # noqa: F401 - fixture
)

TWO = {1, 2}


async def _pass(ctx, scheduler, j, k, deficit_items=frozenset()):
    return await _run(
        ctx,
        scheduler,
        short={k: TWO, j: TWO},
        idle=lambda p: p != 3,
        deficit_items=deficit_items,
        extra_patches=_patches(scheduler, TWO),
    )


async def _route(ctx, scheduler, user, can_read_all, scope):
    async with ctx.session_maker() as db:
        with patch.object(ps, "scheduler", scheduler), patch.object(pq.printer_manager, "get_status", lambda pid: None):
            todo = await pq.queue_todo(db=db, auth_result=(user, can_read_all), printer_scope=scope, actor=user)
    return todo if isinstance(todo, dict) else todo.model_dump()


@pytest.mark.asyncio
async def test_own_jobs_caller_gets_the_safe_unbound_offer(ctx):
    await _mode(ctx)
    k = await _add_item(ctx, position=1, age_hours=49, created_by_id=None)
    j = await _add_item(ctx, position=2, age_hours=1, variants=["X1C"], created_by_id=7)
    scheduler = PrintScheduler()
    for _ in range(2):
        await _pass(ctx, scheduler, j, k)
    assert scheduler.reserved_for_snapshot() == {1: k}

    user = SimpleNamespace(id=7, is_admin=False, has_permission=lambda perm: True)
    own = await _route(ctx, scheduler, user, False, PrinterScope())
    every = await _route(ctx, scheduler, user, True, PrinterScope())
    offered_all = any(jb["short_only"] and jb["can_start"] for jb in _listed(every, j))
    offered_own = any(jb["short_only"] and jb["can_start"] for jb in _listed(own, j))

    # Safe indeed: started unbound, J lands on X1C-2 and X1C-1 stays kept for K.
    await _start(ctx, scheduler, j)
    result = await _pass(ctx, scheduler, j, k)
    assert _dispatched(result) == [j]
    assert (await _get(ctx, j)).printer_id == 2
    assert offered_all, _listed(every, j)
    # Fails on the current code: the same job, the same printers, hidden only
    # because the caller cannot read K.
    assert offered_own, _listed(own, j)


@pytest.mark.asyncio
async def test_scope_caller_gets_the_safe_unbound_offer_beside_a_hidden_pinned_kept_job(ctx):
    """K pinned to X1C-1 (unseen by the caller) and queued first keeps X1C-1; the
    caller sees X1C-2 and X1C-3 and J. J started unbound is safe, yet ``kept_away``
    reads the hidden K as queued after J."""
    await _mode(ctx)
    k = await _add_item(ctx, position=1, age_hours=49, printer_id=1)
    j = await _add_item(ctx, position=2, age_hours=1, variants=["X1C"])
    scheduler = PrintScheduler()
    for _ in range(2):
        await _pass(ctx, scheduler, j, k, {k})
    assert scheduler.reserved_for_snapshot() == {1: k}

    user = SimpleNamespace(id=99, is_admin=False, has_permission=lambda perm: True)
    scoped = await _route(ctx, scheduler, user, True, PrinterScope(frozenset({2, 3})))
    offered = any(jb["short_only"] and jb["can_start"] for jb in _listed(scoped, j))
    full = await _route(ctx, scheduler, user, True, PrinterScope())
    assert any(jb["short_only"] and jb["can_start"] for jb in _listed(full, j)), _listed(full, j)

    await _start(ctx, scheduler, j)
    result = await _pass(ctx, scheduler, j, k, {k})
    assert _dispatched(result) == [j]
    assert (await _get(ctx, j)).printer_id == 2
    assert scheduler.reserved_for_snapshot().get(1) == k
    assert _listed(scoped, j), scoped
    assert offered, _listed(scoped, j)
