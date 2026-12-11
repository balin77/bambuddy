"""The same ask kept quiet by the retell window counts as told.

Any X1C job. Pass 1: X1C-2's plate changer is empty (told). Pass 2: refilled,
everything busy. Pass 3: empty again within 10 minutes (quiet). Pass 4: X1C-3
drops offline without an Auto On plug: a new kind of request, told.
"""

from unittest.mock import AsyncMock

import pytest
from sqlalchemy import update

from backend.app.models.printer import Printer
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)


async def _plates(ctx, remaining):
    async with ctx.session_maker() as db:
        await db.execute(update(Printer).where(Printer.id == 2).values(plate_capacity=5, plates_remaining=remaining))
        await db.commit()


@pytest.mark.asyncio
async def test_new_kind_after_quiet_retell_is_told(ctx):
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    seen = []
    steps = [
        (0, {1, 2, 3}),
        (3, {1, 2, 3}),
        (0, {1, 2, 3}),
        (0, {1, 2}),
    ]
    for remaining, on in steps:
        await _plates(ctx, remaining)
        await _run(ctx, scheduler, waiting=waiting, connected=lambda pid, on=on: pid in on, idle=lambda pid: False)
        seen.append((await _get(ctx, job)).waiting_reason)
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    assert any("Offline" in t for t in told), f"told: {told}\nreasons: {seen}"


@pytest.mark.asyncio
async def test_new_kind_without_busy_spell_is_told(ctx):
    """Control: the same step without the busy spell is told."""
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    seen = []
    for remaining, on in [(0, {1, 2, 3}), (0, {1, 2})]:
        await _plates(ctx, remaining)
        await _run(ctx, scheduler, waiting=waiting, connected=lambda pid, on=on: pid in on, idle=lambda pid: False)
        seen.append((await _get(ctx, job)).waiting_reason)
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    assert any("Offline" in t for t in told), f"told: {told}\nreasons: {seen}"
