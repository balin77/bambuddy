"""A plate changer emptying a second time, hours later, is told again.

X1C-3 is off all day, so an "Any X1C" job never reads busy-only. X1C-2's plate
changer empties at 9:00 (told), is refilled and prints, and empties again at
15:00: that request had ended, so it is told again.
"""

from unittest.mock import AsyncMock

import pytest
from sqlalchemy import update

from backend.app.models.printer import Printer
from backend.app.services.print_scheduler import WAITING_RETELL_SECONDS, PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _mode,
    _run,
    ctx,
)


async def _plates(ctx, remaining):
    async with ctx.session_maker() as db:
        await db.execute(update(Printer).where(Printer.id == 2).values(plate_capacity=5, plates_remaining=remaining))
        await db.commit()


@pytest.mark.asyncio
async def test_plate_changer_emptying_again_is_told(ctx):
    await _mode(ctx, on=False, hours=None)
    await _add_item(ctx)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    on = lambda pid: pid in (1, 2)  # noqa: E731
    busy = lambda pid: False  # noqa: E731
    for remaining in (0, 3, 3, 0):
        await _plates(ctx, remaining)
        await _run(ctx, scheduler, waiting=waiting, connected=on, idle=busy)
        scheduler._waiting_notified = {
            k: (a, t - WAITING_RETELL_SECONDS - 60) for k, (a, t) in scheduler._waiting_notified.items()
        }
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    assert sum("Plate changer empty" in t for t in told) == 2, told
