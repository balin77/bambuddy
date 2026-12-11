"""A model job re-worded quietly keeps its told asks, so the next new request is told."""

from unittest.mock import AsyncMock

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)


def _reasons(waiting):
    return [c.kwargs["waiting_reason"] for c in waiting.await_args_list]


@pytest.mark.asyncio
async def test_new_filament_need_after_quiet_reworded_offline_is_told(ctx):
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)  # Any X1C (1, 2, 3)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    # All three off: told.
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: False)
    first = (await _get(ctx, job)).waiting_reason
    assert first.startswith("Offline"), first
    assert len(_reasons(waiting)) == 1
    # X1C-1 comes back and prints: same ask, quiet (42d7b6701).
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid == 1, idle=lambda pid: False)
    second = (await _get(ctx, job)).waiting_reason
    assert len(_reasons(waiting)) == 1
    # Another pass, nothing changes (the pass-start pruning runs here).
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid == 1, idle=lambda pid: False)
    assert (await _get(ctx, job)).waiting_reason == second
    # X1C-1 finishes and stands idle without the job's filament: a new request.
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid == 1, unmatched_on={1, 2, 3})
    third = (await _get(ctx, job)).waiting_reason
    assert "Waiting for filament" in third or "No matching" in third, third
    assert len(_reasons(waiting)) == 2, f"new filament request lost: {second!r} -> {third!r}, told {_reasons(waiting)}"


@pytest.mark.asyncio
async def test_new_filament_need_right_after_quiet_reworded_offline_is_told(ctx):
    """Same without the extra pass: the rewording pass itself leaves the stored
    reason outside the told asks, so the next pass start drops them."""
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: False)
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid == 1, idle=lambda pid: False)
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid == 1, unmatched_on={1, 2, 3})
    third = (await _get(ctx, job)).waiting_reason
    assert len(_reasons(waiting)) == 2, f"new filament request lost: {third!r}, told {_reasons(waiting)}"
