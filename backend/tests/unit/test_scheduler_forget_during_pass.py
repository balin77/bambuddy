"""``forget_job`` during a pass: the pass does not write the reservation back.

``check_queue`` drops the holds and priorities of jobs forgotten while it ran;
the printer it kept free for such a job is free again too, so Print anyway is
offered there and a start is not refused as busy.
"""

from unittest.mock import AsyncMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _DEFICIT,
    _add_item,
    _mode,
    _run,
    ctx,
)


@pytest.mark.asyncio
async def test_forgotten_job_keeps_no_printer(ctx):  # noqa: F811
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1, age_hours=100)  # past the 48 h wait: has priority
    scheduler = PrintScheduler()

    async def deficit(db, item, *, printer_id=None, ams_mapping=None, require_known=False):
        # The user deletes / starts / edits the job while this pass reads it.
        scheduler.forget_job(item_id)
        return list(_DEFICIT)

    patch_deficit = patch(
        "backend.app.services.print_scheduler.compute_deficit_for_queue_item", AsyncMock(side_effect=deficit)
    )
    await _run(ctx, scheduler, extra_patches=[patch_deficit])

    assert item_id not in scheduler.filament_holds_snapshot()
    assert scheduler.reserved_for_snapshot() == {}, scheduler.reserved_for_snapshot()
    assert 1 not in scheduler.taken_printers_snapshot()
