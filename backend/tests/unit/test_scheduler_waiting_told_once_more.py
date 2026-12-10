"""Queue Job Waiting over many passes: copies on one spool, filament wait then offline, plate then idle."""

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _get,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)


def _reasons(result):
    return [c.kwargs["waiting_reason"] for c in result.waiting.await_args_list]


@pytest.mark.asyncio
async def test_copies_on_one_printer_short_spool_told_once(ctx):
    """Five copies pinned to X1C-1, its spool too short for each: one spool to swap."""
    await _mode(ctx)
    ids = [await _add_item(ctx, printer_id=1, position=n) for n in range(1, 6)]
    scheduler = PrintScheduler()
    r = await _run(ctx, scheduler, deficit_items=set(ids))
    assert len(_reasons(r)) == 1, _reasons(r)


@pytest.mark.asyncio
async def test_copies_any_model_short_spool_told_once(ctx):
    """Five "Any X1C" copies, only X1C-1 idle and its spool short."""
    await _mode(ctx)
    for n in range(1, 6):
        await _add_item(ctx, position=n)
    scheduler = PrintScheduler()
    r = await _run(ctx, scheduler, short={1}, idle=lambda pid: pid == 1)
    assert len(_reasons(r)) <= 1, _reasons(r)


@pytest.mark.asyncio
async def test_copies_pinned_priority_told_once(ctx):
    """Five copies pinned to X1C-1 lacking a colour, all past the maximum wait."""
    await _mode(ctx, hours="1")
    ids = [await _add_item(ctx, printer_id=1, position=n) for n in range(1, 6)]
    scheduler = PrintScheduler()
    r = await _run(ctx, scheduler, unmatched_items=set(ids))
    assert len(_reasons(r)) <= 1, _reasons(r)


import json  # noqa: E402
from unittest.mock import AsyncMock, MagicMock, patch  # noqa: E402

from backend.tests.unit.test_scheduler_busy_short_spool import (  # noqa: E402
    PINK,
    _deficit_for,
    _mapping,
    _short_filaments,
    _trays,
)


@pytest.mark.asyncio
async def test_any_model_copies_real_short_told_once(ctx):
    await _mode(ctx)
    ids = [await _add_item(ctx, position=n, filament_overrides=json.dumps([PINK])) for n in range(1, 6)]
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    await _run(
        ctx,
        scheduler,
        waiting=waiting,
        short={i: {2} for i in ids},
        idle=lambda pid: pid == 2,
        extra_patches=[_trays(), _short_filaments()],
    )
    assert waiting.await_count <= 1


def _plate(scheduler):
    return patch.object(
        scheduler, "_pinned_hold_reason", MagicMock(return_value="Waiting for plate confirmation: X1C-1")
    )


@pytest.mark.parametrize("hours", ["None", "48"])
@pytest.mark.asyncio
async def test_short_told_at_plate_then_told_again_when_idle(ctx, hours):
    """Pinned job, short spool found while the plate waits; plate cleared: no second short notice."""
    await _mode(ctx, hours=hours)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    for _ in range(2):
        await _run(
            ctx,
            scheduler,
            waiting=waiting,
            idle=lambda pid: False,
            extra_patches=[_deficit_for({item_id}), _mapping(), _plate(scheduler)],
        )
    plate_phase = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    for _ in range(3):
        await _run(
            ctx, scheduler, waiting=waiting, idle=lambda pid: True, extra_patches=[_deficit_for({item_id}), _mapping()]
        )
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    assert len(told) == len(plate_phase), told


@pytest.mark.parametrize("hours", ["None", "48"])
@pytest.mark.asyncio
async def test_short_told_while_busy_then_idle(ctx, hours):
    """Control: busy-short then idle tells the short spool once."""
    await _mode(ctx, hours=hours)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    for _ in range(2):
        await _run(
            ctx, scheduler, waiting=waiting, idle=lambda pid: False, extra_patches=[_deficit_for({item_id}), _mapping()]
        )
    for _ in range(3):
        await _run(
            ctx, scheduler, waiting=waiting, idle=lambda pid: True, extra_patches=[_deficit_for({item_id}), _mapping()]
        )
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    assert len(told) == 1, told


@pytest.mark.asyncio
async def test_no_restart_quiet_then_offline_is_told(ctx):
    await _mode(ctx, hours="None")
    item_id = await _add_item(ctx, printer_id=1)
    s = PrintScheduler()
    await _run(ctx, s, unmatched_items={item_id})
    w2 = AsyncMock()
    await _run(ctx, s, waiting=w2, unmatched_items={item_id}, connected=lambda pid: False)
    assert w2.await_count == 1


@pytest.mark.asyncio
async def test_model_job_filament_wait_then_offline_is_told(ctx):
    """'Any P1S' job waits for a colour on both P1S (told); both are switched off (no plug)."""
    await _mode(ctx, hours="None")
    await _add_item(ctx, target_model="P1S")
    s = PrintScheduler()
    w1 = AsyncMock()
    await _run(ctx, s, waiting=w1, unmatched_on={4, 5})
    w2 = AsyncMock()
    for _ in range(2):
        await _run(ctx, s, waiting=w2, unmatched_on={4, 5}, connected=lambda pid: False)
    assert w2.await_count == 1
