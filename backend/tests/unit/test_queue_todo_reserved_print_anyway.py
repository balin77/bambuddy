"""A job that has priority keeps "Print anyway" on the printer kept free for it.

With loaded filament first (#3587) a job past the maximum wait gets priority and
the scheduler keeps its printer free for it (``reserve_for_filament_wait``). That
printer is taken for every other job, but not for the one it is kept for: the
To do entry still offers Print anyway there.
"""

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import TodoJob, build_todo
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _get,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)


@pytest.mark.asyncio
async def test_prioritised_short_job_keeps_print_anyway_on_its_own_reserved_printer(ctx):
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1, position=1, age_hours=49)
    scheduler = PrintScheduler()

    await _run(ctx, scheduler, deficit_items={item_id})

    item = await _get(ctx, item_id)
    assert item.waiting_reason.endswith(" · has priority")
    holds = scheduler.filament_holds_snapshot()
    assert holds.get(item_id), holds
    assert all(f.short for h in holds[item_id] for f in h.filaments)

    taken = scheduler.taken_printers_snapshot()
    kept_for = scheduler.reserved_for_snapshot()
    # This is what GET /queue/todo passes as ``printing`` and what /start refuses.
    todo = build_todo(
        [TodoJob(item_id, "job", frozenset({1}), 1, None, None, False, True)],
        {1: "X1C-1"},
        holds,
        [],
        {},
        [],
        priorities=scheduler.filament_priorities_snapshot(),
        printing=taken,
        kept_for=kept_for,
    )
    jobs = [j for g in todo["groups"] for e in g["entries"] for j in e["jobs"]]
    assert jobs, todo
    # Expected: the printer is kept free for THIS job, so "Print anyway" is offered there.
    assert 1 not in scheduler.taken_printers_snapshot(item_id), (
        f"printer kept free for job {item_id} counts as taken: {taken}"
    )
    assert jobs[0]["short_only_printer_ids"] == [1]
    assert jobs[0]["can_start"] is True


@pytest.mark.asyncio
async def test_prioritised_model_job_keeps_print_anyway_on_the_printer_kept_free_for_it(ctx):
    # "Any X1C" past the maximum wait, short on 2 and 3 (1 prints): 2 is kept free for it.
    await _mode(ctx)
    item_id = await _add_item(ctx, position=1, age_hours=49)
    scheduler = PrintScheduler()

    await _run(ctx, scheduler, short={item_id: {1, 2, 3}}, idle=lambda pid: pid != 1)

    assert (await _get(ctx, item_id)).waiting_reason.endswith(" · has priority")
    assert scheduler.reserved_for_snapshot() == {2: item_id}
    # Taken for any other job, free for the one it is kept for.
    assert 2 in scheduler.taken_printers_snapshot()
    assert 2 not in scheduler.taken_printers_snapshot(item_id)


def test_a_forgotten_job_frees_the_printer_kept_for_it():
    scheduler = PrintScheduler()
    scheduler._reserved_for = {2: 5, 4: 6}
    scheduler._taken_printers = frozenset({2, 3, 4})

    scheduler.forget_job(5)

    assert scheduler.reserved_for_snapshot() == {4: 6}
    assert scheduler.taken_printers_snapshot() == frozenset({3, 4})
