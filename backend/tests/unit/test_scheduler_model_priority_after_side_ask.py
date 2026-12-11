"""A job's side ask told in a pass does not swallow another job's priority notice.

Job 1 (PLA white) has had priority for a while. Job 2 (PETG blue, other file)
reaches its 48 h in the pass where X1C-3 drops off: job 1 tells "Offline" (its
side ask), and job 2's priority notice is told too.
"""

from unittest.mock import AsyncMock, patch

import pytest

from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _add_item
from backend.tests.unit.test_scheduler_model_notice_matrix import MFarm, _setup, ctx  # noqa: F401


@pytest.mark.asyncio
async def test_other_job_priority_told_after_side_ask(ctx):
    f: MFarm = await _setup(ctx, "on48", None, 1, age=50)
    second = await _add_item(ctx, age_hours=40)
    first = f.jobs[0]

    async def unmatched(db, item, printer_id):
        return ["PLA #FFFFFF"] if item.id == first else ["PETG #0000FF"]

    f.more = (patch.object(f.scheduler, "_unmatched_on", AsyncMock(side_effect=unmatched)),)
    f.on = {1, 2, 3}
    f.idle = {1, 2}
    f.unmatched = {1, 2}
    await f.pass_(3)
    # Job 2 reaches its limit, X1C-3 drops off in the same pass.
    f.jobs = [second]
    await f.age(10)
    f.jobs = [first, second]
    f.on = {1, 2}
    await f.pass_(3)
    priority_for_second = [r for _, _, t in f.log for r in t if "PETG" in r and r.endswith("has priority")]
    assert priority_for_second, f.dump()
