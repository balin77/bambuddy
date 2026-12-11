"""A short-spool notice is not told again after a slow refused upload,
also when the in-flight job is the only one in the queue (empty-queue branch).

"Any X1C" forcing pink; X1C-2's pink is short, X1C-3 lacks it, X1C-1 has it.
X1C-2 idle: the short spool is told. X1C-1 frees up: the job goes there, the
upload outlasts a pass (the only pending row is in flight, so the pass takes the
empty-queue branch), then X1C-1 refuses. The spool did not change.
"""

from unittest.mock import MagicMock

import pytest

from backend.tests.unit.test_scheduler_busy_short_spool import _short_filaments, _trays
from backend.tests.unit.test_scheduler_model_notice_matrix import _setup, ctx  # noqa: F401
from backend.tests.unit.test_scheduler_short_spool_notice_matrix import _pink, _short_notices


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["on48", "onNL"])
async def test_short_not_retold_after_slow_refusal_single_job(ctx, mode):
    f = await _setup(ctx, mode, None, 1)
    await _pink(f)
    f.more = (_trays(), _short_filaments())
    f.short = {2}
    f.unmatched = {3}
    f.on = {1, 2, 3}
    f.idle = {2}
    await f.pass_(2)
    assert len(_short_notices(f)) == 1, f.dump()
    for _ in range(3):
        f.idle = {1, 2}
        await f.pass_(1)
        f.idle = {2}
        f.scheduler._inflight[f.jobs[0]] = (MagicMock(), 1)
        await f.pass_(1)
        f.scheduler._inflight.pop(f.jobs[0], None)
        await f.refuse(1)
        f.scheduler._upload_backoff.clear()  # the backoff window is over
        await f.pass_(2)
    short = _short_notices(f)
    assert len(short) == 1, f"{short}\n{f.dump()}"
