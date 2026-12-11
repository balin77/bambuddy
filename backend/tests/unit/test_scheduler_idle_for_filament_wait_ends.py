"""An idle printer's announced standstill ends when its wait ends (#3725).

The standstill is held over only while a job that waited there is on its way to
another printer. In a busy farm something else is nearly always being sent; that
must not keep the entry, or a later, new standstill for the same filament is never
announced.
"""

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.tests.unit.test_scheduler_idle_for_filament_3725 import (  # noqa: F401
    DEFICIT,
    add_item,
    at,
    ctx,
    new_scheduler,
    one_pass,
)


@pytest.mark.asyncio
async def test_new_standstill_announced_after_old_wait_ended_while_farm_sends(ctx):
    scheduler = new_scheduler(ctx)
    a = await add_item(ctx, "Lamp", printer_id=1)
    await one_pass(ctx, scheduler, deficits={a: DEFICIT})
    at(ctx, 300)
    first = await one_pass(ctx, scheduler, deficits={a: DEFICIT})
    first.event.assert_awaited_once()

    # The wait at P1 ends: the job is deleted. The farm keeps sending to X1C one
    # (another job claimed every pass; the upload launch is mocked).
    other = await add_item(ctx, "Other", printer_id=3)
    async with ctx.session_maker() as db:
        await db.delete(await db.get(PrintQueueItem, a))
        await db.commit()
    for t in range(330, 3600, 30):
        at(ctx, t)
        r = await one_pass(ctx, scheduler)
        assert r.launched.called  # something is being sent every pass
    held_over = 1 in scheduler._idle_watch.entries

    # An hour later a new job for P1 lacks the same filament: a new standstill.
    c = await add_item(ctx, "Vase", printer_id=1, position=2)
    at(ctx, 3600)
    await one_pass(ctx, scheduler, deficits={c: DEFICIT})
    at(ctx, 3900)
    due = await one_pass(ctx, scheduler, deficits={c: DEFICIT})
    assert due.event.await_count == 1, f"new standstill at P1 never announced (entry held over: {held_over})"
    del other


@pytest.mark.asyncio
async def test_new_standstill_other_filament_waits_five_minutes(ctx):
    """Held over, the old clock makes a new standstill due at once, without the five minutes."""
    from backend.tests.unit.test_scheduler_idle_for_filament_3725 import PETG

    scheduler = new_scheduler(ctx)
    a = await add_item(ctx, "Lamp", printer_id=1)
    await one_pass(ctx, scheduler, deficits={a: DEFICIT})
    at(ctx, 300)
    (await one_pass(ctx, scheduler, deficits={a: DEFICIT})).event.assert_awaited_once()
    await add_item(ctx, "Other", printer_id=3)
    async with ctx.session_maker() as db:
        await db.delete(await db.get(PrintQueueItem, a))
        await db.commit()
    for t in range(330, 3600, 30):
        at(ctx, t)
        await one_pass(ctx, scheduler)
    c = await add_item(ctx, "Vase", printer_id=1, position=2)
    at(ctx, 3600)
    await one_pass(ctx, scheduler, deficits={c: PETG})
    at(ctx, 3630)
    early = await one_pass(ctx, scheduler, deficits={c: PETG})
    assert early.event.await_count == 0, "announced 30 s into a new standstill (old clock held over)"
