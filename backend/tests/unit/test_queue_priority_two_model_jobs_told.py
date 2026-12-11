"""Two different "Any X1C" jobs gaining priority in one pass are both told.

Loaded filament first on (48 h). Job A (its own file) lacks PLA Red on every X1C,
job B (another file) lacks PETG Blue. Both were queued 50 h ago, so both gain
priority in the same pass and each keeps its own idle X1C free. Two printers to
load with two different filaments: two priority notices are expected.
Copies of one file are told once a pass; jobs of different files are not copies.
"""

from unittest.mock import AsyncMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)


@pytest.mark.asyncio
async def test_two_different_model_jobs_gaining_priority_both_told(ctx):
    await _mode(ctx, on=True, hours="48")
    a = await _add_item(ctx, age_hours=50)
    b = await _add_item(ctx, age_hours=49)
    lacks = {a: ["PLA #FF0000"], b: ["PETG #0000FF"]}

    async def unmatched_on(db, item, printer_id):
        return list(lacks.get(item.id, []))

    scheduler = PrintScheduler()
    waiting = AsyncMock()
    for _ in range(3):
        await _run(
            ctx,
            scheduler,
            waiting=waiting,
            idle=lambda pid: pid in (1, 2, 3),
            extra_patches=(patch.object(scheduler, "_unmatched_on", AsyncMock(side_effect=unmatched_on)),),
        )
    ra, rb = (await _get(ctx, a)).waiting_reason, (await _get(ctx, b)).waiting_reason
    assert ra and ra.endswith("has priority"), ra
    assert rb and rb.endswith("has priority"), rb
    kept = scheduler.reserved_for_snapshot()
    assert set(kept.values()) == {a, b}, kept
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    priority = [r for r in told if r.endswith("has priority")]
    assert len(priority) == 2, f"reasons: A={ra!r} B={rb!r}\ntold: {told}"
