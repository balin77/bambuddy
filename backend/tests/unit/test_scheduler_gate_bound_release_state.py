"""A bound model job sent back to its model when its printer's last print failed.

It never goes back to the failed printer, keeps a Print anyway not given for
that printer and a nozzle mapping every printer of the model shares; a job
with model alternatives goes to another model with its file; a pinned job is
still skipped.
"""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select

from backend.app.models.print_queue import PrintQueueItem, PrintQueueVariant
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _dispatched,
    _get,
    _mode,
    _run,
    ctx,
)


async def _fail_last_on(ctx, printer_id):
    async with ctx.session_maker() as db:
        db.add(
            PrintQueueItem(status="failed", position=0, printer_id=printer_id, completed_at=datetime.now(timezone.utc))
        )
        await db.commit()


@pytest.mark.asyncio
async def test_release_keeps_print_anyway_not_given_at_start(ctx):
    """skip_filament_check set at creation / by Start without a printer (#3210:
    travels with the job). The release code means to drop it only when Start bound
    the job to the failed printer, but drop_printer_resolved() already cleared it."""
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 1)
    item_id = await _add_item(
        ctx, target_model="X1C", printer_id=1, require_previous_success=True, skip_filament_check=True
    )
    scheduler = PrintScheduler()
    await _run(ctx, scheduler, idle=lambda pid: False)
    item = await _get(ctx, item_id)
    assert item.printer_id is None
    assert item.skip_filament_check is True


@pytest.mark.asyncio
async def test_release_keeps_non_rack_nozzle_mapping(ctx):
    """A model assignment keeps a non-rack nozzle mapping (extruder indices are the
    same on every printer of the model); the release drops it."""
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 1)
    item_id = await _add_item(
        ctx, target_model="X1C", printer_id=1, require_previous_success=True, nozzle_mapping="[0, 1]"
    )
    scheduler = PrintScheduler()
    await _run(ctx, scheduler, idle=lambda pid: False)
    item = await _get(ctx, item_id)
    assert item.printer_id is None
    assert item.nozzle_mapping == "[0, 1]"


@pytest.mark.asyncio
async def test_released_job_never_bounces_back_to_failed_printer(ctx):
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 1)
    item_id = await _add_item(ctx, target_model="X1C", printer_id=1, require_previous_success=True)
    scheduler = PrintScheduler()
    sent = []
    for _ in range(3):
        sent += _dispatched(await _run(ctx, scheduler, idle=lambda pid: pid == 1))
    item = await _get(ctx, item_id)
    assert not sent and item.printer_id is None and item.status == "pending", (sent, item.printer_id)


@pytest.mark.asyncio
async def test_pinned_job_on_failed_printer_is_still_skipped(ctx):
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 1)
    item_id = await _add_item(ctx, printer_id=1, require_previous_success=True)
    scheduler = PrintScheduler()
    sent = _dispatched(await _run(ctx, scheduler, idle=lambda pid: True))
    item = await _get(ctx, item_id)
    assert item_id not in sent and item.printer_id == 1 and item.status == "skipped"


@pytest.mark.asyncio
async def test_variant_job_released_goes_to_other_model_with_its_file(ctx):
    """Bound to X1C-1 with the X1C variant folded on; X1C-1 failed, P1S-4 free."""
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 1)
    item_id = await _add_item(ctx, variants=["X1C", "P1S"], require_previous_success=True)
    async with ctx.session_maker() as db:
        variants = (
            (await db.execute(select(PrintQueueVariant).where(PrintQueueVariant.queue_item_id == item_id)))
            .scalars()
            .all()
        )
        by_model = {v.target_model: v for v in variants}
        item = await db.get(PrintQueueItem, item_id)
        item.printer_id = 1
        item.target_model = "X1C"
        item.library_file_id = by_model["X1C"].library_file_id
        item.ams_mapping = "[0]"
        await db.commit()
    scheduler = PrintScheduler()
    sent = []
    for _ in range(2):
        sent += _dispatched(await _run(ctx, scheduler, idle=lambda pid: pid == 4))
    item = await _get(ctx, item_id)
    assert item.status != "skipped"
    assert item_id in sent and item.printer_id == 4, (item.printer_id, item.waiting_reason)
    assert item.target_model == "P1S" and item.library_file_id == by_model["P1S"].library_file_id
