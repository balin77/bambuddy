"""Print anyway for folded model jobs: several free printers, jobs with printer alternatives."""

from unittest.mock import AsyncMock, patch

import pytest

from backend.app.api.routes import print_queue as pq
from backend.app.services import print_scheduler as ps
from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import TodoFilament, TodoJob, build_todo
from backend.tests.unit.test_queue_todo_folded_print_anyway_dispatch import _start
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _dispatched,
    _get,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)

NAMES = {1: "X1C-1", 2: "X1C-2", 3: "X1C-3"}


def _patches(scheduler, short_pids):
    async def short_filaments(db, item, pid):
        if item.skip_filament_check:
            return []
        color = "#00FF00" if item.position == 2 else "#FF0000"
        return [TodoFilament("PLA", color, short=True)] if pid in short_pids else []

    async def short_on(db, item, pid, *, require_known=False):
        return pid in short_pids and not item.skip_filament_check

    return [
        patch.object(scheduler, "_short_filaments_on", AsyncMock(side_effect=short_filaments)),
        patch.object(scheduler, "_filament_short_on", AsyncMock(side_effect=short_on)),
    ]


def _todo(scheduler, jobs):
    with patch.object(ps, "scheduler", scheduler), patch.object(pq.printer_manager, "get_status", lambda pid: None):
        printing = pq._printers_not_free_for_start(NAMES)
        kept_for = pq._kept_free_for(set(NAMES))
    return build_todo(
        jobs,
        NAMES,
        scheduler.filament_holds_snapshot(),
        [],
        {},
        [],
        priorities=scheduler.filament_priorities_snapshot(),
        idle_printers=set(NAMES),
        printing=printing,
        kept_for=kept_for,
    )


def _listed(todo, jid):
    return [jb for g in todo["groups"] for e in g["entries"] for jb in e["jobs"] if jb["id"] == jid]


@pytest.mark.asyncio
async def test_two_free_short_printers_bound_start_goes_to_chosen(ctx):
    """J short on all three X1Cs, X1C-1 kept for K: offered on 2 and 3; started on 3 it prints on 3."""
    await _mode(ctx)
    j = await _add_item(ctx, position=1, age_hours=1)
    k = await _add_item(ctx, position=2, age_hours=49)
    scheduler = PrintScheduler()
    allp = {1, 2, 3}
    for _ in range(2):
        await _run(ctx, scheduler, short={k: allp, j: allp}, extra_patches=_patches(scheduler, allp))
    assert scheduler.reserved_for_snapshot() == {1: k}
    todo = _todo(
        scheduler,
        [
            TodoJob(j, "J", frozenset(NAMES), None, "x1c", "X1C", False, True),
            TodoJob(k, "K", frozenset(NAMES), None, "x1c", "X1C", False, True),
        ],
    )
    offered = {pid for jb in _listed(todo, j) for pid in jb["short_only_printer_ids"]}
    assert 1 not in offered
    await _start(ctx, scheduler, j, printer_id=3)
    result = await _run(ctx, scheduler, short={k: allp, j: allp}, extra_patches=_patches(scheduler, allp))
    assert _dispatched(result) == [j]
    assert (await _get(ctx, j)).printer_id == 3
    assert scheduler.reserved_for_snapshot().get(1) == k


@pytest.mark.asyncio
async def test_variant_job_gets_no_unbound_anyway_beside_a_kept_printer(ctx):
    """#671 job J (not pinnable) ahead of K, both short on X1C-1/2, X1C-1 kept for K.

    The list could only offer J unbound, and started so J would take X1C-1 kept
    for K: it is not offered while a printer is kept for another job.
    """
    await _mode(ctx)
    j = await _add_item(ctx, position=1, age_hours=1, variants=["X1C"])
    k = await _add_item(ctx, position=2, age_hours=49)
    scheduler = PrintScheduler()
    two = {1, 2}
    for _ in range(2):
        await _run(
            ctx, scheduler, short={k: two, j: two}, idle=lambda p: p != 3, extra_patches=_patches(scheduler, two)
        )
    todo = _todo(
        scheduler,
        [
            TodoJob(j, "J", frozenset(NAMES), None, "x1c", "X1C", False, True, pinnable=False),
            TodoJob(k, "K", frozenset(NAMES), None, "x1c", "X1C", False, True),
        ],
    )
    assert scheduler.reserved_for_snapshot() == {1: k}
    # Started without a printer it could take X1C-1, kept for K: not offered.
    assert not any(jb["short_only"] and jb["can_start"] for jb in _listed(todo, j)), _listed(todo, j)
