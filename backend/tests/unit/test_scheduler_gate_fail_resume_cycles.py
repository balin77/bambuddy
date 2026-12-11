"""Repeated fail / Resume cycles of the only printer with the colour, both queue modes."""

import pytest
from sqlalchemy import update

from backend.app.models.print_queue import PrintQueueItem
from backend.tests.unit.test_scheduler_gate_release_notices_day import _bind, _fail_last_on, _farm
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _get
from backend.tests.unit.test_scheduler_model_notice_matrix import ctx  # noqa: F401


async def _resume(f, pid):
    async with f.ctx.session_maker() as db:
        await db.execute(
            update(PrintQueueItem)
            .where(PrintQueueItem.printer_id == pid)
            .where(PrintQueueItem.status.in_(["failed", "aborted"]))
            .values(gate_acknowledged=True)
        )
        await db.commit()
    f.scheduler.forget_gate_failed(pid)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48", "onNL"])
@pytest.mark.parametrize("bound", [False, True])
@pytest.mark.parametrize("short_elsewhere", [False, True])
async def test_fail_resume_cycles(ctx, mode, bound, short_elsewhere):
    f, _ = await _farm(ctx, mode)
    f.short = {2} if short_elsewhere else set()
    f.unmatched = {3} if short_elsewhere else {2, 3}
    # X1C-1 (has pink) prints; others idle in turns.
    f.idle = {3}
    await f.pass_(4)
    for cycle in range(3):
        if bound and cycle == 0:
            await _bind(f, 1)
        await _fail_last_on(ctx, 1)
        f.plate_wait = {1}
        for other in (2, 3, 2):
            f.idle = {other}
            await f.pass_(8)
        f.skip(1800)
        await f.pass_(2)
        await _resume(f, 1)
        await f.pass_(3)  # plate still to clear
        f.plate_wait = set()
        f.idle = set()  # X1C-1 starts something else
        await f.pass_(6)
        f.skip(900)
    item = await _get(ctx, f.jobs[0])
    storms, lost = f.analyse(mode != "off")
    # Filament-to-filament rewording stays quiet (decided): drop filament kinds.
    lost = [
        m
        for m in lost
        if not any(w in m.split(" not told")[0] for w in ("Waiting for filament", "#", "PLA", "No matching"))
    ]
    assert not storms, "\n".join(storms) + "\n" + f.dump()
    assert not lost, "\n".join(lost) + "\n" + f.dump()
    assert item.status == "pending"


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48", "onNL"])
@pytest.mark.parametrize("lacks", [True, False])
async def test_failed_idle_printer_not_told_idle_for_filament(ctx, mode, lacks):
    """X1C-1's last print failed, its plate is cleared but no Resume: idle, gate closed."""
    f, idle_told = await _farm(ctx, mode)
    f.short = set() if lacks else {1}
    f.unmatched = {1, 2, 3} if lacks else {2, 3}
    await _fail_last_on(ctx, 1)
    f.idle = {1}
    await f.pass_(20)
    told = [c.args[0] for c in idle_told.await_args_list]
    storms, lost = f.analyse(mode != "off")
    assert 1 not in told, (told, f.dump())
    assert not storms, "\n".join(storms) + "\n" + f.dump()
    item = await _get(ctx, f.jobs[0])
    assert "last print failed" in (item.waiting_reason or "").lower(), f.dump()
