"""An offline printer whose last print failed is not held for filament.

Its last known trays may lack the colour, but it cannot take the job until
the user resumes it: no filament wait, no idle-for-filament clock.
"""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import TodoFilament
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)

RED = TodoFilament("PLA", "FF0000")


async def _fail_last_on(ctx, printer_id):
    async with ctx.session_maker() as db:
        db.add(
            PrintQueueItem(status="failed", position=0, printer_id=printer_id, completed_at=datetime.now(timezone.utc))
        )
        await db.commit()


@pytest.mark.asyncio
async def test_offline_failed_printer_gets_no_filament_wait(ctx):
    """X1C-1/3 print; X1C-2 is off, its last print failed and its last trays lack red."""
    await _mode(ctx, on=True, hours=None)
    await _fail_last_on(ctx, 2)
    item_id = await _add_item(ctx, require_previous_success=True, required_filament_types='["PLA"]')
    scheduler = PrintScheduler()
    filament_notice = AsyncMock()

    def shortfall(pid, *a, **k):
        return [("PLA (Red)", RED)] if pid == 2 else []

    await _run(
        ctx,
        scheduler,
        idle=lambda pid: False,
        connected=lambda pid: pid != 2,
        extra_patches=(
            patch.object(scheduler, "_cached_filament_shortfall_entries", side_effect=shortfall),
            patch.object(scheduler, "_notify_filament_wait_once", filament_notice),
        ),
    )

    reason = (await _get(ctx, item_id)).waiting_reason or ""
    # The printer cannot take the job until resumed: no filament is asked of it.
    problems = []
    if "X1C-2" in reason and "Waiting for filament" in reason:
        problems.append(reason)
    if 2 in scheduler._pass_filament_blocks:
        problems.append(("blocks", scheduler._pass_filament_blocks))
    if filament_notice.await_count:
        problems.append(("notice", filament_notice.await_args_list))
    assert not problems, problems

