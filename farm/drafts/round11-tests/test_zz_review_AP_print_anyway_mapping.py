"""Review AP: Print anyway answered on the dispatch mapping keeps the stale stored one.

A staged pinned job stored mapping [1]; tray 1 now holds PETG (conflict), so
dispatch would match again and use tray 3 (PLA). Tray 3 is short too. Start
asks the short spool on [3] (since d675c8ead/e3a7bf628) and the user answers
Print anyway for tray 3. skip_filament_check then makes _ensure_ams_mapping
keep the stored [1] unchecked, so slot 1 prints PETG from tray 1: the job goes
out on a mapping nobody was asked about.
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
            slot_id=1, ams_id=0, tray_id=tray - 1, filament_type="PLA", required_grams=300.0, remaining_grams=40.0
        )
    ]


async def test_print_anyway_releases_on_the_mapping_it_asked(
    async_client, db_session, printer_factory, archive_factory
):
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
        # Tray 3 (PLA) is short; tray 1 (PETG) would not be asked.
        return _short(3) if mapping == [3] else []

    with (
        patch("backend.app.api.routes.print_queue.compute_deficit_for_queue_item", side_effect=deficit),
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", side_effect=deficit),
        patch.object(scheduler, "missing_filament_for_start", AsyncMock(return_value=None)),
        patch.object(scheduler, "_planned_mapping", AsyncMock(return_value=[3])),
        patch.object(scheduler, "_stored_mapping_conflict", AsyncMock(return_value="slot 1 tray 1 holds PETG")),
        patch.object(scheduler, "_compute_ams_mapping_for_printer", AsyncMock(return_value=[3])),
    ):
        r = await async_client.post(f"/api/v1/queue/{item.id}/start")
        assert r.status_code == 409 and r.json()["detail"]["code"] == "insufficient_filament"
        asked_tray = r.json()["detail"]["deficit"][0]["tray_id"]
        assert asked_tray == 2  # tray 3, the one dispatch would use

        # The user answers Print anyway, as useStartQueueItem sends it.
        r2 = await async_client.post(f"/api/v1/queue/{item.id}/start", params={"skip_filament_check": "true"})
        assert r2.status_code == 200, r2.json()

        await db_session.refresh(item)
        # What dispatch does next with the released job.
        await scheduler._ensure_ams_mapping(db_session, printer.id, item)
        await db_session.refresh(item)

    assert json.loads(item.ams_mapping) == [3], (
        f"Print anyway was asked for tray 3, but the job is released on {item.ams_mapping}: "
        "slot 1 prints from tray 1, which holds another filament"
    )
