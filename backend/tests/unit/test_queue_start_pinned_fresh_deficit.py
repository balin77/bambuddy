"""Start asks a pinned job's spools afresh, not as the last pass found them.

A spool replaced after the last pass must not be reported short (nor a used-up
one fine) when the user presses Start.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.services.filament_deficit import FilamentDeficit
from backend.app.services.print_scheduler import PrintScheduler

pytestmark = pytest.mark.asyncio


def _short() -> list[FilamentDeficit]:
    return [
        FilamentDeficit(
            slot_id=1, ams_id=0, tray_id=0, filament_type="PLA", required_grams=505.0, remaining_grams=196.0
        )
    ]


async def test_start_check_does_not_reuse_last_pass_deficit():
    scheduler = PrintScheduler()
    item = SimpleNamespace(
        id=7,
        archive_id=1,
        library_file_id=None,
        plate_id=None,
        filament_overrides=None,
        printer_id=1,
        ams_mapping=None,
        skip_filament_check=False,
    )
    state = {"short": True}

    async def deficit(_db, _item, *, printer_id=None, ams_mapping=None, require_known=False):
        return _short() if state["short"] and ams_mapping else []

    with (
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", side_effect=deficit),
        patch.object(scheduler, "_compute_ams_mapping_for_printer", AsyncMock(return_value=[0])),
    ):
        # The last pass (busy hold behind a plate wait) found the spool short.
        assert await scheduler._short_while_busy(None, item)
        # The user swaps in a full spool, then presses Start before the next pass.
        state["short"] = False
        found = await scheduler.pinned_job_filament_deficit(None, item)
    assert found == [], f"Start reports the replaced spool as short from the last pass's memo: {found!r}"
