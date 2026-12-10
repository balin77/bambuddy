"""Notices across many passes for one pinned printer (``_told_asks``)."""

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import update

from backend.app.models.library import LibraryFile
from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    _set,
    ctx,
)


def _plate(on):
    return patch(
        "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
        MagicMock(side_effect=lambda pid: on and pid == 1),
    )


async def _trash(ctx, item_id, on):
    item = await _get(ctx, item_id)
    async with ctx.session_maker() as db:
        await db.execute(
            update(LibraryFile)
            .where(LibraryFile.id == item.library_file_id)
            .values(deleted_at=datetime.now(timezone.utc) if on else None)
        )
        await db.commit()


async def _row(ctx, item_id, **values):
    async with ctx.session_maker() as db:
        await db.execute(update(PrintQueueItem).where(PrintQueueItem.id == item_id).values(**values))
        await db.commit()


def _plates(waiting):
    return [
        c.kwargs["waiting_reason"]
        for c in waiting.await_args_list
        if c.kwargs["waiting_reason"].startswith("Waiting for plate")
    ]


BUSY = lambda pid: pid != 1  # noqa: E731
IDLE = lambda pid: True  # noqa: E731
OFF = lambda pid: pid != 1  # noqa: E731


@pytest.mark.asyncio
async def test_plate_told_before_trash_then_new_plate_after_restore(ctx):
    """A told plate P1, file trashed, P1 cleared, another print leaves P2, file restored: P2 is news."""
    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    a = await _add_item(ctx, printer_id=1, position=1)
    s = PrintScheduler()
    w = AsyncMock()
    await _run(ctx, s, waiting=w, idle=BUSY, extra_patches=(_plate(True),))  # P1: told
    assert len(_plates(w)) == 1
    await _trash(ctx, a, True)
    await _run(ctx, s, waiting=w, idle=BUSY, extra_patches=(_plate(True),))  # trashed: told
    # P1 cleared, a print started from the printer itself runs and ends, A still trashed.
    await _run(ctx, s, waiting=w, idle=BUSY, extra_patches=(_plate(False),))
    await _run(ctx, s, waiting=w, idle=BUSY, extra_patches=(_plate(True),))  # P2 left
    await _trash(ctx, a, False)
    await _run(ctx, s, waiting=w, idle=BUSY, extra_patches=(_plate(True),))
    assert (await _get(ctx, a)).waiting_reason.startswith("Waiting for plate")
    assert len(_plates(w)) == 2, [c.kwargs["waiting_reason"] for c in w.await_args_list]


@pytest.mark.asyncio
async def test_long_day_two_jobs_one_printer_staged_front_job(ctx):
    """Long day, printer X1C-1, jobs A (front) and B (behind), loaded filament first off.

    1. A ends printing earlier -> plate P1: told once (A), B quiet as a copy.
    2. Offline flap during P1, three times: nothing new.
    3. Door opens (interlock, quiet) and closes: nothing new.
    4. P1 cleared, A's colour is not loaded: A is staged (#2799); B goes out and prints.
    5. B ends -> plate P2. Nobody else waits; the user loads the colour and starts A.
       A now waits for plate P2: this is news (P2 was never told by the queue).
    """
    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    a = await _add_item(ctx, printer_id=1, position=1)
    b = await _add_item(ctx, printer_id=1, position=2)
    s = PrintScheduler()
    w = AsyncMock()
    # 1
    await _run(ctx, s, waiting=w, idle=BUSY, extra_patches=(_plate(True),))
    await _run(ctx, s, waiting=w, idle=BUSY, extra_patches=(_plate(True),))
    assert len(_plates(w)) == 1
    # 2
    for _ in range(3):
        await _run(ctx, s, waiting=w, connected=OFF)
        await _run(ctx, s, waiting=w, idle=BUSY, extra_patches=(_plate(True),))
    assert len(_plates(w)) == 1
    offline = [c for c in w.await_args_list if c.kwargs["waiting_reason"].startswith("Offline")]
    assert len(offline) == 1, [c.kwargs["waiting_reason"] for c in w.await_args_list]
    # 4: plate cleared, A staged for an unmatched colour, B dispatched
    launched = MagicMock()
    await _run(ctx, s, waiting=w, launched=launched, unmatched_items={a}, extra_patches=(_plate(False),))
    assert (await _get(ctx, a)).manual_start
    assert launched.called
    await _row(ctx, b, status="printing")
    await _run(ctx, s, waiting=w, idle=BUSY, unmatched_items={a}, extra_patches=(_plate(False),))
    await _row(ctx, b, status="completed")
    # 5: P2 left; A still staged for a pass, then started by the user
    await _run(ctx, s, waiting=w, idle=BUSY, unmatched_items={a}, extra_patches=(_plate(True),))
    await _row(ctx, a, manual_start=False)
    n_before = len(_plates(w))
    await _run(ctx, s, waiting=w, idle=BUSY, extra_patches=(_plate(True),))
    assert (await _get(ctx, a)).waiting_reason.startswith("Waiting for plate")
    assert len(_plates(w)) == n_before + 1, [c.kwargs["waiting_reason"] for c in w.await_args_list]


@pytest.mark.asyncio
async def test_restart_during_plate_wait_then_offline_flap(ctx):
    """Plate told, restart, printer flaps offline once: Offline is news, the same plate is not."""
    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    await _add_item(ctx, printer_id=1, position=1)
    w = AsyncMock()
    await _run(ctx, PrintScheduler(), waiting=w, idle=BUSY, extra_patches=(_plate(True),))
    s = PrintScheduler()  # restart
    await _run(ctx, s, waiting=w, idle=BUSY, extra_patches=(_plate(True),))
    await _run(ctx, s, waiting=w, connected=OFF)
    await _run(ctx, s, waiting=w, idle=BUSY, extra_patches=(_plate(True),))
    assert len(_plates(w)) == 1, [c.kwargs["waiting_reason"] for c in w.await_args_list]
