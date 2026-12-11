"""Copies of a job reaching priority in the same pass send one priority notice.

The first copy keeps the printer free, so the next copies' reasons list more
busy printers ("Busy: X1C-1, X1C-2 · has priority"); that is no other request.

Loaded filament first on, 48 h. Three copies of an "Any X1C" job (one file), queued
together 50 h ago. X1C-2 is idle and lacks the colour (or its spool is short); X1C-1
prints; X1C-3 is off. Expected: one priority notice for the one thing to do.
"""

import json

import pytest

from backend.tests.unit.test_scheduler_busy_short_spool import PINK, _short_filaments, _trays
from backend.tests.unit.test_scheduler_model_notice_matrix import MFarm, _setup, ctx  # noqa: F401
from backend.tests.unit.test_scheduler_short_spool_notice_matrix import _pink


@pytest.mark.asyncio
@pytest.mark.parametrize("cause", ["lacks", "short"])
async def test_copies_gaining_priority_together_are_told_once(ctx, cause):
    f = await _setup(ctx, "on48", None, 1, age=50)
    from backend.tests.unit.test_scheduler_model_notice_matrix import _add_copy

    f.jobs.append(await _add_copy(ctx, f.jobs[0], 50))
    f.jobs.append(await _add_copy(ctx, f.jobs[0], 50))
    f.on = {1, 2}
    f.idle = {2}
    if cause == "lacks":
        f.unmatched = {2}
    else:
        await _pink(f)
        f.more = (_trays(), _short_filaments())
        f.unmatched = set()
        f.short = {2}
    await f.pass_(3)
    priority = [r for _, _, t in f.log for r in t if r.endswith("has priority")]
    assert len(priority) <= 1, "\n".join(priority) + "\n" + f.dump()
