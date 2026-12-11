"""A model job bound to a printer whose last print then failed goes back to its model.

A model job ("Any X1C", only if the previous print succeeded) is bound to
X1C-1 by the deficit gate (staged, short spool), or by Print anyway with a
printer chosen in the To do list. Staged, it does not keep X1C-1 from other
jobs; another job then fails there. Print anyway on the To do entry must not
get the job skipped as "Previous print failed or was aborted" while X1C-2 is
free and its last print succeeded; and Start does not bind it to X1C-1.
"""

from datetime import datetime, timezone

import pytest
from fastapi import HTTPException

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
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
async def test_print_anyway_on_bound_model_job_after_failure_is_not_skipped(ctx):
    """Fails on current code: the job is skipped instead of printed or held."""
    await _mode(ctx, on=False, hours=None)
    await _fail_last_on(ctx, 1)
    # What Start / Print anyway leaves: bound to X1C-1, manual_start cleared, check skipped.
    item_id = await _add_item(
        ctx,
        target_model="X1C",
        printer_id=1,
        require_previous_success=True,
        skip_filament_check=True,
    )
    scheduler = PrintScheduler()

    await _run(ctx, scheduler, idle=lambda pid: pid in (1, 2))

    item = await _get(ctx, item_id)
    assert item.status != "skipped", (item.status, item.error_message, item.printer_id)


@pytest.mark.asyncio
async def test_start_route_bind_refuses_failed_printer(ctx):
    """Fails on current code: binding a gated model job to a failed printer is accepted."""
    from unittest.mock import patch

    from backend.app.api.routes.print_queue import _ensure_model_job_can_take

    await _fail_last_on(ctx, 1)
    item_id = await _add_item(ctx, target_model="X1C", require_previous_success=True)
    with (
        patch("backend.app.services.print_scheduler.async_session", ctx.session_maker),
        patch("backend.app.core.database.async_session", ctx.session_maker),
    ):
        async with ctx.session_maker() as db:
            from sqlalchemy import select
            from sqlalchemy.orm import selectinload

            item = (
                await db.execute(
                    select(PrintQueueItem)
                    .where(PrintQueueItem.id == item_id)
                    .options(selectinload(PrintQueueItem.variants))
                )
            ).scalar_one()
            with pytest.raises(HTTPException):
                await _ensure_model_job_can_take(db, item, 1)
