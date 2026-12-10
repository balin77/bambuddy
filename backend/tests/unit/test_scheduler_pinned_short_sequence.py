"""A pinned job with a short spool over many passes, restarts and gates."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_busy_short_spool import _deficit_for, _mapping
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _get,
    _mode,
    _run,
    _set,
    ctx,  # noqa: F401 - fixture
)


def _plate(on: bool):
    return patch(
        "backend.app.services.print_scheduler._plate_clear_holds",
        MagicMock(side_effect=lambda pid, req: on and pid == 1),
    )


async def _age(ctx, item_id, hours):
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import select

    from backend.app.models.print_queue import PrintQueueItem

    async with ctx.session_maker() as db:
        it = (await db.execute(select(PrintQueueItem).where(PrintQueueItem.id == item_id))).scalar_one()
        it.created_at = (datetime.now(timezone.utc) - timedelta(hours=hours)).replace(tzinfo=None)
        await db.commit()


@pytest.mark.asyncio
async def test_pinned_short_long_sequence(ctx):
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1)
    waiting = AsyncMock()
    log = []

    async def step(sched, label, *, idle, plate=False, connected=lambda pid: True, n=2):
        for _ in range(n):
            await _run(
                ctx,
                sched,
                waiting=waiting,
                idle=idle,
                connected=connected,
                extra_patches=[_deficit_for({item_id}), _mapping(), _plate(plate)],
            )
        log.append((label, (await _get(ctx, item_id)).waiting_reason, waiting.await_count))

    s = PrintScheduler()
    await step(s, "busy", idle=lambda pid: False)
    await step(s, "idle", idle=lambda pid: True)
    await step(s, "plate", idle=lambda pid: False, plate=True)
    await step(s, "idle2", idle=lambda pid: True)
    await step(s, "busy2", idle=lambda pid: False)
    s = PrintScheduler()  # restart
    await step(s, "restart-busy", idle=lambda pid: False)
    await step(s, "restart-idle", idle=lambda pid: True)
    await _age(ctx, item_id, 60)
    await step(s, "priority-idle", idle=lambda pid: True)
    await step(s, "priority-busy", idle=lambda pid: False)
    await step(s, "priority-idle2", idle=lambda pid: True)
    s = PrintScheduler()  # restart
    await step(s, "restart-priority-busy", idle=lambda pid: False)
    await step(s, "restart-priority-idle", idle=lambda pid: True)
    # short told once, the plate once, priority once
    assert waiting.await_count == 3
