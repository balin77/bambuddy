"""Start's pinned-job check reads the mapping the dispatch would use, not a stale stored one.

Dispatch (`_ensure_ams_mapping`) drops a stored mapping that no longer fits the
printer (`_stored_mapping_conflict`, e.g. the tray now holds another type) and
recomputes it, and fills a fitting mapping's unresolved slots
(`_fill_unresolved_slots`). `pinned_job_filament_deficit` asks the same
mapping, so Start reports what the print would really be short of.
"""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.services.filament_deficit import FilamentDeficit
from backend.app.services.print_scheduler import PrintScheduler

pytestmark = pytest.mark.asyncio


def _short(tray):
    return [
        FilamentDeficit(
            slot_id=1, ams_id=0, tray_id=tray, filament_type="PLA", required_grams=40.0, remaining_grams=10.0
        )
    ]


def _item(mapping):
    return SimpleNamespace(
        id=7,
        archive_id=1,
        library_file_id=None,
        plate_id=None,
        filament_overrides=None,
        printer_id=1,
        ams_mapping=json.dumps(mapping),
        skip_filament_check=False,
    )


async def test_conflicting_stored_mapping_is_not_reported_short():
    """Stored [0] no longer fits (tray 0 now holds PETG, 10 g); dispatch would map tray 1 (full PLA)."""
    scheduler = PrintScheduler()
    item = _item([0])

    async def deficit(_db, it, *, printer_id=None, ams_mapping=None, require_known=False):
        mapping = ams_mapping if ams_mapping is not None else json.loads(it.ams_mapping)
        return _short(0) if mapping == [0] else []

    with (
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", side_effect=deficit),
        patch.object(scheduler, "_stored_mapping_conflict", AsyncMock(return_value="slot 1 type mismatch")),
        patch.object(scheduler, "_compute_ams_mapping_for_printer", AsyncMock(return_value=[1])),
    ):
        planned = await scheduler._planned_mapping(None, item, 1, quiet=True)
        found = await scheduler.pinned_job_filament_deficit(None, item)
    assert planned == [1]
    assert found == [], f"Start reports the tray dispatch would not use as short: {found!r}"


async def test_unresolved_slot_of_stored_mapping_is_asked():
    """Stored [-1, 2]: dispatch fills slot 1 with tray 0, whose spool is short."""
    scheduler = PrintScheduler()
    item = _item([-1, 2])

    async def deficit(_db, it, *, printer_id=None, ams_mapping=None, require_known=False):
        mapping = ams_mapping if ams_mapping is not None else json.loads(it.ams_mapping)
        return _short(0) if mapping and mapping[0] == 0 else []

    with (
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", side_effect=deficit),
        patch.object(scheduler, "_stored_mapping_conflict", AsyncMock(return_value=None)),
        patch.object(scheduler, "_fill_unresolved_slots", AsyncMock(return_value=[0, 2])),
    ):
        planned = await scheduler._planned_mapping(None, item, 1, quiet=True)
        found = await scheduler.pinned_job_filament_deficit(None, item)
    assert planned == [0, 2]
    assert found, "Start lets the job go although the slot dispatch fills is short"
