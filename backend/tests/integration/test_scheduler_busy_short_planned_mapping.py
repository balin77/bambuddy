"""A pinned job whose stored mapping no longer fits its printer.

Dispatch drops such a mapping and maps the job again, and fills the gaps of
one that fits. Start and the busy-printer hold (To do entry and short-spool
notice) ask that same mapping, not the stored one as it is: "Print anyway"
on a stale short spool would set skip_filament_check, and
``_ensure_ams_mapping`` would then keep the stale mapping.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.filament_deficit import FilamentDeficit
from backend.app.services.print_scheduler import scheduler

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


def _short(tray: int) -> list[FilamentDeficit]:
    return [
        FilamentDeficit(
            slot_id=1, ams_id=0, tray_id=tray, filament_type="PLA", required_grams=40.0, remaining_grams=10.0
        )
    ]


async def _deficit(_db, item, *, printer_id=None, ams_mapping=None, require_known=False):
    mapping = ams_mapping if ams_mapping is not None else json.loads(item.ams_mapping or "null")
    return _short(0) if mapping == [0] else []


async def test_start_does_not_ask_short_spool_of_stale_stored_mapping(
    async_client, db_session, printer_factory, archive_factory
):
    printer = await printer_factory(name="P1S left", model="P1S")
    archive = await archive_factory(printer.id)
    # Stored [0]: tray 0 now holds PETG (10 g); the job's PLA is full in tray 1.
    item = PrintQueueItem(
        printer_id=printer.id, archive_id=archive.id, status="pending", position=1, ams_mapping=json.dumps([0])
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    with (
        patch("backend.app.api.routes.print_queue.compute_deficit_for_queue_item", side_effect=_deficit),
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", side_effect=_deficit),
        patch.object(scheduler, "missing_filament_for_start", AsyncMock(return_value=None)),
        patch.object(scheduler, "_stored_mapping_conflict", AsyncMock(return_value="slot 1: tray 0 holds PETG")),
        patch.object(scheduler, "_compute_ams_mapping_for_printer", AsyncMock(return_value=[1])),
    ):
        assert await scheduler.pinned_job_filament_deficit(db_session, item) == []
        r = await async_client.post(f"/api/v1/queue/{item.id}/start")
    assert r.status_code == 200, (
        "Start asks about the short spool in tray 0, which dispatch would not use "
        f"(the stored mapping does not fit): {r.status_code} {r.text}"
    )


async def test_short_while_busy_ignores_stale_stored_mapping():
    """hold_busy_short (To do + notification) reads the same stale mapping."""
    from types import SimpleNamespace

    item = SimpleNamespace(
        id=7,
        archive_id=1,
        library_file_id=None,
        plate_id=None,
        filament_overrides=None,
        printer_id=1,
        ams_mapping=json.dumps([0]),
        skip_filament_check=False,
    )
    with (
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", side_effect=_deficit),
        patch.object(scheduler, "_stored_mapping_conflict", AsyncMock(return_value="slot 1: tray 0 holds PETG")),
        patch.object(scheduler, "_compute_ams_mapping_for_printer", AsyncMock(return_value=[1])),
        patch.object(scheduler, "_deficit_on", AsyncMock(return_value=[])),
    ):
        found = await scheduler._short_while_busy(None, item)
    assert found == [], f"busy printer's To do names tray 0 short although dispatch maps tray 1: {found!r}"


async def test_short_while_busy_asks_gap_dispatch_fills():
    """Stored [-1, 2]: dispatch fills slot 1 with tray 0, whose spool is short."""
    from types import SimpleNamespace

    item = SimpleNamespace(
        id=8,
        archive_id=1,
        library_file_id=None,
        plate_id=None,
        filament_overrides=None,
        printer_id=1,
        ams_mapping=json.dumps([-1, 2]),
        skip_filament_check=False,
    )

    async def deficit(_db, it, *, printer_id=None, ams_mapping=None, require_known=False):
        mapping = ams_mapping if ams_mapping is not None else json.loads(it.ams_mapping)
        return _short(0) if mapping and mapping[0] == 0 else []

    with (
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", side_effect=deficit),
        patch.object(scheduler, "_stored_mapping_conflict", AsyncMock(return_value=None)),
        patch.object(scheduler, "_fill_unresolved_slots", AsyncMock(return_value=[0, 2])),
    ):
        found = await scheduler._short_while_busy(None, item)
    assert found, "busy printer's To do misses the short spool dispatch would map into the gap"
