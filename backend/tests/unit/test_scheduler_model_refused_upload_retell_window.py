"""A model job told "Plate changer empty" and released after a refused upload.

More than 10 minutes later it tells the plate changer again; within 10 minutes
it stays quiet."""

import pytest
from sqlalchemy import update

from backend.app.models.print_queue import PrintQueueItem
from backend.tests.unit.test_scheduler_model_notice_matrix import MFarm, _setup, ctx  # noqa: F401


@pytest.mark.asyncio
@pytest.mark.parametrize("gap,expect", [(60, False), (700, True)])
async def test_refused_upload_then_same_ask(ctx, gap, expect):
    f: MFarm = await _setup(ctx, "off", None, 1)
    await f.plates_set(2, 0)
    f.on = {1, 2, 3}
    f.idle = {2}
    f.unmatched = set()
    await f.pass_(2)
    assert any("Plate changer" in r for _, _, t in f.log for r in t), f.dump()
    f.skip(gap)
    # The model assignment clears the reason (print_scheduler.py "Assign printer and start").
    async with ctx.session_maker() as db:
        await db.execute(update(PrintQueueItem).where(PrintQueueItem.id == f.jobs[0]).values(waiting_reason=None))
        await db.commit()
    await f.refuse(3)
    n = len(f.log)
    await f.pass_(2)
    again = [r for _, _, t in f.log[n:] for r in t if "Plate changer" in r]
    assert bool(again) is expect, f.dump()
