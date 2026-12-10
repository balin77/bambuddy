"""Behind a gate (plate wait, empty plate changer, interlock), a short spool plus a missing filament is not short only."""

from unittest.mock import patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import TodoJob, build_todo
from backend.tests.unit.test_scheduler_busy_short_spool import _deficit_for, _mapping
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)

pytestmark = pytest.mark.asyncio


async def test_plate_wait_short_plus_missing_offers_no_print_anyway(ctx):
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    await _run(
        ctx,
        scheduler,
        idle=lambda pid: False,
        unmatched_items={item_id},
        extra_patches=[
            _deficit_for({item_id}),
            _mapping(),
            patch("backend.app.services.print_scheduler._plate_clear_holds", lambda pid, req: True),
        ],
    )
    reason = (await _get(ctx, item_id)).waiting_reason
    assert reason.startswith("Waiting for plate confirmation"), reason
    holds = scheduler.filament_holds_snapshot()
    assert holds.get(item_id)
    job = TodoJob(item_id, "job", frozenset({1}), 1, None, None, False, True)
    # Awaiting plate clear: connected, not printing, not taken by the scheduler.
    out = build_todo([job], {1: "X1C-1"}, holds, [1], {}, [], idle_printers={1})
    listed = [j for g in out["groups"] for e in g["entries"] if e["kind"] == "load_filament" for j in e["jobs"]]
    assert listed, out
    assert listed[0]["short_only"] is False and not listed[0]["can_start"], (
        "Print anyway offered for a job that also lacks Earth Brown: its skip skips the missing-filament gate"
    )
