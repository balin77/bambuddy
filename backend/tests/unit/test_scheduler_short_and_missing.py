"""A pinned job short on one spool and lacking another filament altogether.

With loaded filament first, the hold names both, so the To do list does not
read the job as waiting for a short spool only and offers no "Print anyway",
whose skip_filament_check would also skip the missing-filament gate (#2799).
"""

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import TodoJob, build_todo

from .test_scheduler_loaded_filament_first_3587 import _add_item, _get, _mode, _run, ctx  # noqa: F401


@pytest.mark.asyncio
async def test_short_plus_missing_is_not_short_only(ctx):  # noqa: F811
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()

    await _run(ctx, scheduler, deficit_items={item_id}, unmatched_items={item_id})

    reason = (await _get(ctx, item_id)).waiting_reason
    assert "needs 120 g" in reason and "Earth Brown" in reason, reason
    holds = scheduler.filament_holds_snapshot()
    fils = [f for h in holds[item_id] for f in h.filaments]
    job = TodoJob(item_id, "job", frozenset({1}), 1, None, None, False, True)
    out = build_todo([job], {1: "X1C-1"}, holds, [], {}, [], idle_printers={1})
    listed = out["groups"][0]["entries"][0]["jobs"][0]
    # The job lacks Earth Brown altogether: no "Print anyway" for it.
    assert any(not f.short for f in fils), "the missing filament is not in the hold"
    assert listed["short_only"] is False
    assert listed["short_only_printer_ids"] == []
