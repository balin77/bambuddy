"""Queue Job Waiting is not told again after a refused upload that outlasted a pass.

As test_scheduler_model_refused_upload_no_retell, but the upload to X1C-3 is still
in flight when the next pass runs (`_inflight`): that pass does not select the row,
but keeps what was told. After the refusal the plate-changer request told a minute
before is not told again.
"""

from unittest.mock import MagicMock

import pytest

from backend.app.services.print_scheduler import _wait_ask_kinds
from backend.tests.unit.test_scheduler_model_notice_matrix import _setup, ctx  # noqa: F401


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48"])
async def test_slow_refused_upload_does_not_retell_plate_changer(ctx, mode):
    f = await _setup(ctx, mode, None, 1)
    await f.plates_set(2, 0)
    f.on = {1, 2, 3}
    f.unmatched = set()
    f.idle = {2}
    await f.pass_(2)
    first = [r for _, _, t in f.log for r in t]
    assert any("Plate changer empty" in r for r in first), f.dump()
    f.idle = {2, 3}  # X1C-3 finished: the job goes there
    await f.pass_(1)
    f.idle = {2}
    f.scheduler._inflight[f.jobs[0]] = (MagicMock(), 3)  # upload still running
    await f.pass_(1)
    f.scheduler._inflight.pop(f.jobs[0], None)
    await f.refuse(3)
    n = len(f.log)
    await f.pass_(3)
    later = [r for _, _, t in f.log[n:] for r in t]
    plate_again = [r for r in later if "Plate changer empty" in _wait_ask_kinds(r)]
    assert not plate_again, f"{later}\n{f.dump()}"
