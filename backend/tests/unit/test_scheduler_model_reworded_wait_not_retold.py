"""A model job's unchanged ask, re-worded as printers come and go."""

from unittest.mock import AsyncMock

import pytest

from backend.app.services.print_scheduler import WAITING_RETELL_SECONDS, PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)


def _reasons(waiting):
    return [c.kwargs["waiting_reason"] for c in waiting.await_args_list]


def _age_notices(scheduler, seconds=WAITING_RETELL_SECONDS + 60):
    """Let time pass: what was told was told ``seconds`` ago."""
    scheduler._waiting_notified = {k: (a, t - seconds) for k, (a, t) in scheduler._waiting_notified.items()}


@pytest.mark.asyncio
async def test_filament_wait_reworded_by_printers_is_not_told_again(ctx):
    """Mode off. Nobody loads the colour; the job's ask never changes. Over the
    night X1C-2 and later X1C-3 finish their prints and stand idle without it.
    Each change only adds a printer name to the same "Waiting for filament"
    (the comment at the elif says: a filament wait again "changes its words as
    printers come and go"), yet each is told as a fresh Queue Job Waiting."""
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)  # Any X1C
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    lacking = {1, 2, 3}
    await _run(ctx, scheduler, waiting=waiting, unmatched_on=lacking, idle=lambda pid: pid == 1)
    first = (await _get(ctx, job)).waiting_reason
    assert first.startswith("Waiting for filament"), first
    assert _reasons(waiting) == [first]
    for idle_set in ({1, 2}, {1, 2, 3}):
        _age_notices(scheduler)
        await _run(ctx, scheduler, waiting=waiting, unmatched_on=lacking, idle=lambda pid, s=idle_set: pid in s)
    reasons = _reasons(waiting)
    assert len(reasons) == 1, f"the same ask told {len(reasons)} times: {reasons}"


@pytest.mark.asyncio
async def test_cross_model_filament_wait_reworded_is_not_told_each_pass(ctx):
    """Mode off, a job with X1C and P1S files, nobody loads its colour. The
    P1S/X1C printers finish prints one after another (no ten minutes needed:
    the printer names sit inside the cross-model "<model>: Waiting for
    filament: <names>" part, which `_what_wait_asks` does not normalise). Every
    printer that frees up sends another Queue Job Waiting for the same ask."""
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx, variants=["X1C", "P1S"])
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    lacking = {1, 2, 3, 4, 5}
    for idle_set in ({1}, {1, 2}, {1, 2, 3}, {2, 3}, {3}):
        await _run(ctx, scheduler, waiting=waiting, unmatched_on=lacking, idle=lambda pid, s=idle_set: pid in s)
    reasons = _reasons(waiting)
    assert (await _get(ctx, job)).status == "pending"
    assert len(reasons) == 1, f"the same ask told {len(reasons)} times: {reasons}"
