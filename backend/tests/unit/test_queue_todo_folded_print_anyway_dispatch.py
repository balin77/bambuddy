"""Print anyway for a model job folded beside a kept-free printer, end to end.

"Any X1C" job J and K (past the maximum wait, priority) are both held only by
short spools on X1C-1 and X1C-2; the pass keeps X1C-1 free for K. The list
folds J under X1C-1 and offers Print anyway on X1C-2. The start route is called
as the To do list calls it, then the next pass runs: J goes to X1C-2, not to
X1C-1 (kept for K), whichever of the two is queued first.
"""

from unittest.mock import AsyncMock, patch

import pytest

from backend.app.api.routes import print_queue as pq
from backend.app.core.printer_scope import PrinterScope
from backend.app.services import print_scheduler as ps
from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import TodoFilament, TodoJob, build_todo
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _dispatched,
    _get,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)

NAMES = {1: "X1C-1", 2: "X1C-2", 3: "X1C-3"}


def _short_patch(scheduler):
    """Both printers short for every job; Print anyway (skip) answers "not short", as the real checks do."""

    async def short_filaments(db, item, pid):
        if item.skip_filament_check:
            return []
        return [TodoFilament("PLA", "#FF0000" if pid == 1 else "#0000FF", short=True)]

    async def short_on(db, item, pid, *, require_known=False):
        return pid in (1, 2) and not item.skip_filament_check

    return [
        patch.object(scheduler, "_short_filaments_on", AsyncMock(side_effect=short_filaments)),
        patch.object(scheduler, "_filament_short_on", AsyncMock(side_effect=short_on)),
    ]


async def _setup(ctx, *, j_first=True):
    await _mode(ctx)
    if j_first:
        j = await _add_item(ctx, position=1, age_hours=1)
        k = await _add_item(ctx, position=2, age_hours=49)
    else:
        k = await _add_item(ctx, position=1, age_hours=49)
        j = await _add_item(ctx, position=2, age_hours=1)
    scheduler = PrintScheduler()
    for _ in range(2):
        await _run(
            ctx,
            scheduler,
            short={k: {1, 2}, j: {1, 2}},
            idle=lambda pid: pid != 3,
            extra_patches=_short_patch(scheduler),
        )
    return j, k, scheduler


def _todo_for(scheduler, j, k):
    with patch.object(ps, "scheduler", scheduler), patch.object(pq.printer_manager, "get_status", lambda pid: None):
        printing = pq._printers_not_free_for_start(NAMES)
        kept_for = pq._kept_free_for(set(NAMES))
    return build_todo(
        [
            TodoJob(j, "J", frozenset(NAMES), None, "x1c", "X1C", False, True),
            TodoJob(k, "K", frozenset(NAMES), None, "x1c", "X1C", False, True),
        ],
        NAMES,
        scheduler.filament_holds_snapshot(),
        [],
        {},
        [],
        priorities=scheduler.filament_priorities_snapshot(),
        idle_printers={1, 2},
        printing=printing,
        kept_for=kept_for,
    )


async def _start(ctx, scheduler, item_id, printer_id=None):
    async with ctx.session_maker() as db:
        with patch.object(ps, "scheduler", scheduler), patch.object(pq.printer_manager, "get_status", lambda pid: None):
            return await pq.start_queue_item(
                item_id,
                skip_filament_check=True,
                printer_id=printer_id,
                db=db,
                auth_result=(None, True),
                printer_scope=PrinterScope(),
                actor=None,
            )


@pytest.mark.asyncio
@pytest.mark.parametrize("j_first", [True, False])
async def test_print_anyway_goes_to_the_free_short_printer(ctx, j_first):
    j, k, scheduler = await _setup(ctx, j_first=j_first)
    assert scheduler.reserved_for_snapshot() == {1: k}
    todo = _todo_for(scheduler, j, k)
    listed = [jb for g in todo["groups"] for e in g["entries"] for jb in e["jobs"] if jb["id"] == j]
    offered = {pid for jb in listed for pid in jb["short_only_printer_ids"]}
    assert offered == {2}, listed
    assert not any(jb["short_only"] and not jb["short_only_printer_ids"] for jb in listed), listed

    await _start(ctx, scheduler, j, printer_id=2)
    item = await _get(ctx, j)
    assert item.skip_filament_check

    result = await _run(
        ctx,
        scheduler,
        short={k: {1, 2}, j: {1, 2}},
        idle=lambda pid: pid != 3,
        extra_patches=_short_patch(scheduler),
    )
    assert _dispatched(result) == [j], (_dispatched(result), (await _get(ctx, j)).waiting_reason)
    assert (await _get(ctx, j)).printer_id == 2
    # K keeps X1C-1.
    assert scheduler.reserved_for_snapshot().get(1) == k


@pytest.mark.asyncio
async def test_kept_printer_is_neither_offered_nor_accepted(ctx):
    """The route refuses J on X1C-1 (kept for K) with 409, and the list offers it there by name only on X1C-2."""
    from fastapi import HTTPException

    j, k, scheduler = await _setup(ctx, j_first=True)
    todo = _todo_for(scheduler, j, k)
    listed = [jb for g in todo["groups"] for e in g["entries"] for jb in e["jobs"] if jb["id"] == j]
    assert {p["id"] for jb in listed for p in jb.get("short_only_elsewhere", [])} == {2}
    async with ctx.session_maker() as db:
        with (
            patch.object(ps, "scheduler", scheduler),
            patch.object(pq.printer_manager, "get_status", lambda pid: None),
            pytest.raises(HTTPException) as err,
        ):
            await pq.start_queue_item(
                j,
                skip_filament_check=True,
                printer_id=1,
                db=db,
                auth_result=(None, True),
                printer_scope=PrinterScope(),
                actor=None,
            )
    assert err.value.status_code == 409


@pytest.mark.asyncio
async def test_control_j_fit_on_kept_printer_without_skip(ctx):
    """J (ahead of K) whose spool on X1C-1 becomes fit takes X1C-1: kept-free blocks only later jobs."""
    j, k, scheduler = await _setup(ctx, j_first=True)

    async def short_filaments(db, item, pid):
        if item.id == j:
            return [] if pid == 1 else [TodoFilament("PLA", "#0000FF", short=True)]
        return [TodoFilament("PLA", "#FF0000" if pid == 1 else "#0000FF", short=True)]

    async def short_on(db, item, pid, *, require_known=False):
        return pid in ((2,) if item.id == j else (1, 2))

    result = await _run(
        ctx,
        scheduler,
        short={k: {1, 2}, j: {2}},
        idle=lambda pid: pid != 3,
        extra_patches=[
            patch.object(scheduler, "_short_filaments_on", AsyncMock(side_effect=short_filaments)),
            patch.object(scheduler, "_filament_short_on", AsyncMock(side_effect=short_on)),
        ],
    )
    # By design kept-free blocks only later jobs: a fit J ahead of K takes X1C-1.
    assert _dispatched(result) == [j]
    assert (await _get(ctx, j)).printer_id == 1
