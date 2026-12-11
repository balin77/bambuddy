"""A model job whose first filament wait already has priority is told once.

The priority filament notice and the notice of what it asks beside the filament
go out in the same pass with the same text: only one of them is sent.
"""

import pytest

from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _add_item, _mode, ctx  # noqa: F401
from backend.tests.unit.test_scheduler_model_farm_day_simulation import Farm


def _told(f: Farm) -> list[str]:
    return [r for _, _, told in f.log for r in told]


@pytest.mark.asyncio
@pytest.mark.parametrize("hours", ["48", None])
async def test_priority_at_first_wait_with_offline_printer_told_once(ctx, hours):
    """One "Any X1C" job queued 50 h ago; X1C-1 idle lacking the colour, X1C-3 off without a plug."""
    await _mode(ctx, on=True, hours=hours)
    f = Farm(ctx)
    f.job = await _add_item(ctx, age_hours=50)
    f.on = {1, 2}
    f.unmatched = {1}
    f.idle = {1}
    await f.pass_(1)
    told = _told(f)
    assert len(told) == 1, "\n".join(told)
