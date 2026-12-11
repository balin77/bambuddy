"""Short-spool notices over many passes (#3725), broad combinations.

"Any X1C" job forcing PLA Sakura Pink; X1C-2's pink spool is short (needs 260 g),
X1C-1 lacks the pink, X1C-3 rotates through plate confirmation / offline / printing.
Mode off / on 48 h / on no limit, 1 or 3 copies, with restart, edit and priority reached.
"""

import json

import pytest
from sqlalchemy import update

from backend.app.models.print_queue import PrintQueueItem
from backend.tests.unit.test_scheduler_busy_short_spool import PINK, _short_filaments, _trays
from backend.tests.unit.test_scheduler_model_notice_matrix import MODES, MFarm, _setup, ctx  # noqa: F401


async def _pink(f: MFarm):
    async with f.ctx.session_maker() as db:
        await db.execute(
            update(PrintQueueItem).where(PrintQueueItem.id.in_(f.jobs)).values(filament_overrides=json.dumps([PINK]))
        )
        await db.commit()


def _short_notices(f: MFarm):
    t0 = f.log[0][0]
    # The short-spool notice itself; the job gaining priority is told with its whole
    # reason, which names the short spool in the same words but ends with the suffix.
    return [(t - t0, r) for t, _, told in f.log for r in told if r.startswith("Not enough") and " · " not in r]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48", "onNL"])
@pytest.mark.parametrize("copies", [1, 3])
@pytest.mark.parametrize("passes_each", [1, 3, 8])
async def test_short_spool_rotation(ctx, mode, copies, passes_each):
    f = await _setup(ctx, mode, None, copies)
    await _pink(f)
    f.more = (_trays(), _short_filaments())
    f.short = {2}
    f.unmatched = {1}
    f.on = {1, 2, 3}
    situations = [
        ({2}, set(), {1, 2, 3}),  # X1C-2 idle, short
        (set(), set(), {1, 2, 3}),  # all busy (X1C-2 busy short)
        ({1}, set(), {1, 2, 3}),  # X1C-1 idle lacking
        ({3}, {3}, {1, 2, 3}),  # X1C-3 plate to confirm
        (set(), set(), {1, 2}),  # X1C-3 offline
        ({1, 2}, set(), {1, 2, 3}),  # both idle
    ]
    for r in range(36):
        f.idle, f.plate_wait, f.on = (set(x) for x in situations[r % len(situations)])
        if r == 12:
            f.restart()
        if r == 18:
            for j in f.jobs:
                f.scheduler.forget_job(j)
        if r == 24:
            await f.age(60)
        await f.pass_(passes_each)
        if r % 4 == 3:
            f.skip(900)
    storms, lost = f.analyse(MODES[mode][0])
    short = _short_notices(f)
    # Decided: once per job and spool; a restart does not tell again (saved with the idle watch).
    msg = "\n".join(storms[:10] + lost[:10] + [f"{t:.0f}s {r}" for t, r in short]) + "\n" + f.dump(12000)
    # Lost filament kinds are not checked here: X1C-1's lacking colour comes from a fake
    # ("PLA #FFFFFF") while X1C-3's is the real pink, which a real farm would not mix.
    assert not storms, msg
    assert len(short) <= 1, msg
