"""A farm day for an "Any X1C" job, all inside one 10-minute window.

X1C-1 lacks the job's colour and alternates between idle (a filament wait) and
printing other jobs; X1C-2's plate changer empties and is refilled now and then;
X1C-3 stays off. Nothing new is asked after the first notices (the colour, the
plate changer, the offline printer), so nothing more is told within the window.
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
@pytest.mark.parametrize("mode_on", [True, False])
async def test_alternating_printers_do_not_retell_known_asks(ctx, mode_on):
    await _mode(ctx, on=mode_on, hours="48" if mode_on else None)
    job = await _add_item(ctx)  # Any X1C
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    on = {1, 2}
    seen = []
    for cycle in range(6):
        empty = cycle % 2 == 0  # X1C-2's plate changer: empty, refilled, empty, ...
        for x1_idle in (True, False):
            await _plates(ctx, 0 if empty else 3)
            await _run(
                ctx,
                scheduler,
                waiting=waiting,
                connected=lambda pid: pid in on,
                idle=lambda pid, i=x1_idle: pid == 1 and i,
                unmatched_on={1},
            )
            seen.append((await _get(ctx, job)).waiting_reason)
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    assert len(told) <= 3, (
        f"told {len(told)} times within minutes:\n" + "\n".join(told) + "\n--- reasons:\n" + "\n".join(seen)
    )
