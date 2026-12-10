"""Start (POST /queue/{id}/start) asks a pinned job on the mapping dispatch would use."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.filament_deficit import FilamentDeficit
from backend.app.services.print_scheduler import scheduler

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


def _short(slot: int = 1) -> list[FilamentDeficit]:
    return [
        FilamentDeficit(
            slot_id=slot, ams_id=0, tray_id=1, filament_type="PETG", required_grams=300.0, remaining_grams=40.0
        )
    ]


async def test_staged_pinned_job_stored_mapping_dispatch_drops_is_not_asked_short(
    async_client, db_session, printer_factory, archive_factory
):
    """A staged job's stored mapping names tray 1, which now holds another
    filament (a small PETG spool); dispatch drops that mapping (conflict) and
    starts with tray 3 (the PLA, plenty left). Start still asks the stored
    tray's spool and returns 409 "short"; Print anyway then sets
    skip_filament_check, and _ensure_ams_mapping keeps the stored mapping
    unchecked, so slot 1 prints from the PETG tray."""
    printer = await printer_factory(name="P1S right", model="P1S")
    archive = await archive_factory(printer.id)
    item = PrintQueueItem(
        printer_id=printer.id,
        archive_id=archive.id,
        status="pending",
        position=1,
        manual_start=True,
        ams_mapping=json.dumps([1]),
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    async def deficit(_db, it, *, printer_id=None, ams_mapping=None, require_known=False):
        mapping = ams_mapping if ams_mapping is not None else json.loads(it.ams_mapping or "null")
        return _short() if mapping == [1] else []

    with (
        patch("backend.app.api.routes.print_queue.compute_deficit_for_queue_item", side_effect=deficit),
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", side_effect=deficit),
        patch.object(scheduler, "missing_filament_for_start", AsyncMock(return_value=None)),
        # What dispatch would start with: the stored mapping conflicts, a fresh match picks tray 3.
        patch.object(scheduler, "_planned_mapping", AsyncMock(return_value=[3])),
        patch.object(scheduler, "_stored_mapping_conflict", AsyncMock(return_value="slot 1 tray 1 holds PETG")),
    ):
        r = await async_client.post(f"/api/v1/queue/{item.id}/start")
    assert r.status_code == 200, (
        f"Start asked about the stored tray's spool that dispatch would not use: {r.status_code} {r.json()}"
    )
