"""A model job whose To do entry opens on a printer that is taken.

The job is held only by short spools on X1C-1 (taken: kept free for another
job, or printing now) and on X1C-2 (free; another held job's entry is there).
The start route accepts Print anyway on X1C-2, so the list offers it too.
"""

from backend.app.services.queue_todo import FilamentHold, TodoFilament, TodoJob, build_todo


def test_model_job_short_on_a_free_printer_keeps_print_anyway_there():
    red = TodoFilament("PLA", "#FF0000", short=True)
    blue = TodoFilament("PLA", "#0000FF", short=True)
    green = TodoFilament("PETG", "#00FF00", short=True)
    other = 5  # held on X1C-2 only, first in the queue: X1C-2's entry is its
    job = 6  # held on both printers, only by short spools
    todo = build_todo(
        [
            TodoJob(other, "other", frozenset({1, 2}), None, "x1c", "X1C", False, True),
            TodoJob(job, "job", frozenset({1, 2}), None, "x1c", "X1C", False, True),
        ],
        {1: "X1C-1", 2: "X1C-2"},
        {
            other: [FilamentHold(other, 2, "X1C", (green,))],
            job: [FilamentHold(job, 1, "X1C", (red,)), FilamentHold(job, 2, "X1C", (blue,))],
        },
        [],
        {},
        [],
        idle_printers={1, 2},
        # X1C-1 is kept free for a third job (or prints now): GET /queue/todo passes it here.
        printing={1},
        kept_for={1: 99},
    )
    listed = [
        (g["printer_name"], [p["id"] for p in e["printers"]], j)
        for g in todo["groups"]
        for e in g["entries"]
        for j in e["jobs"]
        if j["id"] == job
    ]
    assert listed, todo
    offered = {pid for _n, _p, j in listed for pid in j["short_only_printer_ids"]}
    unbound = any(j["short_only"] and not j["short_only_printer_ids"] for _n, _p, j in listed)
    # The start route accepts Print anyway on X1C-2 (not printing, not taken).
    assert 2 in offered or unbound, listed


# ---------------------------------------------------------------------------
# The same from a real scheduler pass: "Any X1C" job J (queued first) and job K
# (past the maximum wait, has priority) are both short on X1C-1 and X1C-2. The
# pass keeps X1C-1 free for K; J's holds on both printers stay recorded. The
# list folds J into K's entry on X1C-1 and offers J no Print anyway, while the
# start route would take J on X1C-2.
# ---------------------------------------------------------------------------

from unittest.mock import AsyncMock, patch  # noqa: E402

import pytest  # noqa: E402

from backend.app.api.routes import print_queue as pq  # noqa: E402
from backend.app.services import print_scheduler as ps  # noqa: E402
from backend.app.services.print_scheduler import PrintScheduler  # noqa: E402
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: E402
    _add_item,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)


@pytest.mark.asyncio
async def test_pass_kept_free_printer_hides_print_anyway_on_the_free_one(ctx):
    await _mode(ctx)
    j = await _add_item(ctx, position=1, age_hours=1)
    k = await _add_item(ctx, position=2, age_hours=49)
    scheduler = PrintScheduler()

    async def short_filaments(db, item, pid):
        return [TodoFilament("PLA", "#FF0000" if pid == 1 else "#0000FF", short=True)]

    for _ in range(2):
        await _run(
            ctx,
            scheduler,
            short={k: {1, 2}, j: {1, 2}},
            idle=lambda pid: pid != 3,
            extra_patches=[patch.object(scheduler, "_short_filaments_on", AsyncMock(side_effect=short_filaments))],
        )
    assert scheduler.reserved_for_snapshot() == {1: k}
    assert {h.printer_id for h in scheduler.filament_holds_snapshot()[j]} == {1, 2}

    with patch.object(ps, "scheduler", scheduler), patch.object(pq.printer_manager, "get_status", lambda pid: None):
        printing = pq._printers_not_free_for_start({1: "X1C-1", 2: "X1C-2", 3: "X1C-3"})
        kept_for = pq._kept_free_for({1, 2, 3})
        route_refuses_j_on_2 = 2 in pq._printers_not_free_for_start({2}, j)
    assert not route_refuses_j_on_2

    todo = build_todo(
        [
            TodoJob(j, "J", frozenset({1, 2, 3}), None, "x1c", "X1C", False, True),
            TodoJob(k, "K", frozenset({1, 2, 3}), None, "x1c", "X1C", False, True),
        ],
        {1: "X1C-1", 2: "X1C-2", 3: "X1C-3"},
        scheduler.filament_holds_snapshot(),
        [],
        {},
        [],
        priorities=scheduler.filament_priorities_snapshot(),
        idle_printers={1, 2},
        printing=printing,
        kept_for=kept_for,
    )
    listed = [jb for g in todo["groups"] for e in g["entries"] for jb in e["jobs"] if jb["id"] == j]
    assert listed, todo
    offered = {pid for jb in listed for pid in jb["short_only_printer_ids"]}
    unbound = any(jb["short_only"] and not jb["short_only_printer_ids"] for jb in listed)
    assert 2 in offered or unbound, listed
