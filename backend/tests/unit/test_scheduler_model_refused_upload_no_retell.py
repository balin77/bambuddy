"""A refused upload of a model job does not retell what its notice said just before.

Mode off, "Any X1C": X1C-2's plate changer is empty (told: "Plate changer empty: X1C-2 |
Busy: X1C-1, X1C-3"). A minute later X1C-3 finishes; the job goes there, the upload is
refused (one "X1C-3 is not accepting files" notice) and the job returns to the pool. The
next pass's "X1C-3 is not accepting files … | Plate changer empty: X1C-2 | Busy: X1C-1"
asks for nothing new: neither the refusal nor the plate changer is told again.
"""

import pytest

from backend.app.services.print_scheduler import _wait_ask_kinds
from backend.tests.unit.test_scheduler_model_notice_matrix import MFarm, _setup, ctx  # noqa: F401


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48"])
@pytest.mark.parametrize("copies", [1, 3])
async def test_refused_upload_does_not_retell_plate_changer(ctx, mode, copies):
    f = await _setup(ctx, mode, None, copies)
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
    await f.refuse(3)
    n = len(f.log)
    await f.pass_(3)
    later = [r for _, _, t in f.log[n:] for r in t]
    plate_again = [r for r in later if "Plate changer empty" in _wait_ask_kinds(r)]
    assert not plate_again, f"{later}\n{f.dump()}"
