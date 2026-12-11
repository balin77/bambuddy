"""The per-pass priority notice key (`_filament_notice_key`).

The key tells copies apart from other jobs by ``library_file_id`` / ``archive_id``.
A two-model (variant) job stores neither: the API refuses to combine variants
with ``archive_id`` / ``library_file_id`` ("the variants are the files"), so every
variant job carries ``(None, None)`` until a pass folds a variant onto the row.
"""

from unittest.mock import AsyncMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)


async def _two_jobs_gain_priority(ctx, **fields):
    await _mode(ctx, on=True, hours="48")
    a = await _add_item(ctx, age_hours=50, **fields)
    b = await _add_item(ctx, age_hours=49, **fields)
    lacks = {a: ["PLA #FF0000"], b: ["PETG #0000FF"]}

    async def unmatched_on(db, item, printer_id):
        return list(lacks.get(item.id, []))

    scheduler = PrintScheduler()
    waiting = AsyncMock()
    for _ in range(3):
        await _run(
            ctx,
            scheduler,
            waiting=waiting,
            idle=lambda pid: True,
            extra_patches=(patch.object(scheduler, "_unmatched_on", AsyncMock(side_effect=unmatched_on)),),
        )
    ra, rb = (await _get(ctx, a)).waiting_reason, (await _get(ctx, b)).waiting_reason
    told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    return a, b, ra, rb, told, scheduler


@pytest.mark.asyncio
async def test_control_two_variant_jobs_with_own_library_file_both_told(ctx):
    """As the test helper builds them (a library file on the row): both told."""
    a, b, ra, rb, told, scheduler = await _two_jobs_gain_priority(ctx, variants=["X1C", "P1S"])
    assert ra.endswith("has priority") and rb.endswith("has priority"), (ra, rb)
    assert set(scheduler.reserved_for_snapshot().values()) == {a, b}
    assert len([r for r in told if r.endswith("has priority")]) == 2, told


@pytest.mark.asyncio
async def test_two_different_variant_jobs_gaining_priority_both_told(ctx):
    """As the API stores them (no library file, no archive on the row).

    Two different two-model jobs, each lacking another filament, each keeping its
    own printer free: two things to load, two notices expected.
    """
    a, b, ra, rb, told, scheduler = await _two_jobs_gain_priority(ctx, variants=["X1C", "P1S"], library_file_id=None)
    assert ra.endswith("has priority") and rb.endswith("has priority"), (ra, rb)
    assert set(scheduler.reserved_for_snapshot().values()) == {a, b}
    priority = [r for r in told if r.endswith("has priority")]
    assert len(priority) == 2, f"A={ra!r}\nB={rb!r}\ntold={told}"
