"""A job with model alternatives (#671) bound to a printer by the scheduler is
not skipped as "Previous print failed or was aborted" when a print fails on
that printer while another candidate printer is free: it goes back to its
models.
"""

from datetime import datetime, timezone

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)


@pytest.mark.asyncio
async def test_bound_cross_model_job_skipped_after_failure(ctx):
    await _mode(ctx, on=False, hours=None)
    async with ctx.session_maker() as db:
        db.add(PrintQueueItem(status="failed", position=0, printer_id=1, completed_at=datetime.now(timezone.utc)))
        await db.commit()
    # As the scheduler leaves it after _resolve_variant + staging on X1C-1.
    item_id = await _add_item(
        ctx, variants=["X1C", "P1S"], target_model="X1C", printer_id=1, require_previous_success=True
    )
    await _run(ctx, PrintScheduler(), idle=lambda pid: pid in (1, 4))
    item = await _get(ctx, item_id)
    assert item.status != "skipped", (item.status, item.error_message)
