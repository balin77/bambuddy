"""Print anyway on a pinned job whose stored mapping is longer than the fresh match.

A slicer-sent mapping (virtual printer, ``save_ams_mapping``) covers every
filament of the project, so it is longer than the matcher's, which ends at the
plate's last used slot: stored ``[0, -1]`` for a plate that prints slot 1 only.
Tray 0 now holds PETG; Start asks on the fresh match ``[1]`` (tray 1 short).
Print anyway must release the job on the mapping it was asked about, not keep
``[0, -1]``, which dispatch sends unchecked under the skip.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.filament_deficit import FilamentDeficit
from backend.app.services.print_scheduler import scheduler

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _deficit(_db, item, *, printer_id=None, ams_mapping=None, require_known=False):
    mapping = ams_mapping if ams_mapping is not None else json.loads(item.ams_mapping or "null")
    if mapping and mapping[0] == 1:
        return [
            FilamentDeficit(
                slot_id=1, ams_id=0, tray_id=1, filament_type="PLA", required_grams=40.0, remaining_grams=10.0
            )
        ]
    return []


async def test_print_anyway_with_longer_stored_mapping_releases_the_mapping_asked_about(
    async_client, db_session, printer_factory, archive_factory
):
    printer = await printer_factory(name="P1S left", model="P1S")
    archive = await archive_factory(printer.id)
    item = PrintQueueItem(
        printer_id=printer.id, archive_id=archive.id, status="pending", position=1, ams_mapping=json.dumps([0, -1])
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    conflict = AsyncMock(return_value="slot 1 points at tray 0, which holds PETG")
    compute = AsyncMock(return_value=[1])
    with (
        patch("backend.app.services.print_scheduler.printer_manager.is_connected", return_value=True),
        patch("backend.app.api.routes.print_queue.compute_deficit_for_queue_item", side_effect=_deficit),
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", side_effect=_deficit),
        patch.object(scheduler, "missing_filament_for_start", AsyncMock(return_value=None)),
        patch.object(scheduler, "_stored_mapping_conflict", conflict),
        patch.object(scheduler, "_compute_ams_mapping_for_printer", compute),
    ):
        r = await async_client.post(f"/api/v1/queue/{item.id}/start")
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["deficit"][0]["tray_id"] == 1
        r = await async_client.post(f"/api/v1/queue/{item.id}/start?skip_filament_check=true")
        assert r.status_code == 200, r.text
        await db_session.refresh(item)
        assert item.skip_filament_check

        await scheduler._ensure_ams_mapping(db_session, printer.id, item)

    sent = json.loads(item.ams_mapping)
    assert sent[0] == 1, (
        f"Print anyway was answered for tray 1, but dispatch sends {sent} "
        "(tray 0 holds PETG) unchecked: the stored mapping is longer than the fresh match"
    )
