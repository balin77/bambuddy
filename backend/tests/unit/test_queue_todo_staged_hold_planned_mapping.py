"""A staged pinned job's carried hold is re-read on the mapping Start would use.

The job prints PLA (slot 1) and PETG (slot 2). It was staged because no PLA was
loaded: dispatch stored the partial mapping [-1, 3] (PETG in tray 3) and held
it. Then PLA is loaded into tray 0. Start reads the mapping dispatch would
start with (gap filled: [0, 3]) and finds nothing missing, so the "To do"
recheck no longer asks to load PLA either.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import _UNMATCHED_HOLD_PREFIX, PrintScheduler

REQS = [
    {"slot_id": 1, "type": "PLA", "color": "#FF0000", "color_name": "Red"},
    {"slot_id": 2, "type": "PETG", "color": "#0000FF", "color_name": "Blue"},
]
LOADED = [
    {"global_tray_id": 0, "type": "PLA", "color": "#FF0000"},
    {"global_tray_id": 3, "type": "PETG", "color": "#0000FF"},
]


def _scheduler():
    scheduler = PrintScheduler()
    scheduler._build_loaded_filaments = MagicMock(return_value=LOADED)
    scheduler._get_filament_requirements = AsyncMock(side_effect=lambda *_a, **_k: [dict(r) for r in REQS])
    scheduler._apply_filament_overrides = MagicMock()
    scheduler._stored_mapping_conflict = AsyncMock(return_value=None)  # [-1, 3] fits: tray 3 holds PETG

    async def compute(_db, _pid, _item, *, only_slots=None, **_kw):
        # The matcher finds PLA in tray 0 for the gap.
        return [0, -1] if only_slots == {1} else [0, 3]

    scheduler._compute_ams_mapping_for_printer = AsyncMock(side_effect=compute)
    scheduler._no_stock_left = AsyncMock(return_value=False)
    return scheduler


def _item():
    return MagicMock(
        id=41,
        printer_id=8,
        target_model=None,
        filament_short=False,
        skip_filament_check=False,
        filament_overrides=None,
        ams_mapping="[-1, 3]",
        waiting_reason=f"{_UNMATCHED_HOLD_PREFIX} PLA Red",
    )


@pytest.mark.asyncio
async def test_staged_hold_agrees_with_start_once_the_filament_is_loaded():
    scheduler = _scheduler()
    item = _item()
    with patch("backend.app.services.print_scheduler.printer_manager.get_status", return_value=MagicMock()):
        start_missing = await scheduler.missing_filament_for_start(AsyncMock(), item)
        todo = await scheduler._staged_hold_filaments(AsyncMock(), item, "P1S")

    assert start_missing is None  # Start: nothing missing, it releases the job
    assert todo == [], (
        f"To do still asks to load {[f.type for f in todo]} although it is loaded (tray 0) "
        "and Start would release the job: the recheck reads the stored [-1, 3], not the planned [0, 3]"
    )
