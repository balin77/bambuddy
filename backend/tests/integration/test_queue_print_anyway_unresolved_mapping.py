"""Print anyway keeps a stored tray where the new match finds none.

A pinned job keeps a resolved mapping ([254], the external spool of an AMS-less
printer). The spool now holds another filament, so the stored mapping conflicts
and the fresh match finds nothing: [-1]. Start asks "PLA is missing", the person
answers Print anyway. Storing [-1] would have dispatch clear it as the #2589
artifact and fail the job (#2771); the stored [254] is kept, as asked.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import scheduler

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_print_anyway_does_not_turn_a_resolved_mapping_into_all_unresolved(
    async_client, db_session, printer_factory, archive_factory
):
    printer = await printer_factory(name="A1 mini", model="A1M")
    archive = await archive_factory(printer.id)
    item = PrintQueueItem(
        printer_id=printer.id, archive_id=archive.id, status="pending", position=1, ams_mapping=json.dumps([254])
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    with (
        patch("backend.app.services.print_scheduler.printer_manager.is_connected", return_value=True),
        patch("backend.app.api.routes.print_queue.compute_deficit_for_queue_item", AsyncMock(return_value=[])),
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", AsyncMock(return_value=[])),
        patch.object(scheduler, "missing_filament_for_start", AsyncMock(return_value=["PLA Black"])),
        patch.object(
            scheduler, "_stored_mapping_conflict", AsyncMock(return_value="slot 1: external spool holds PETG")
        ),
        patch.object(scheduler, "_compute_ams_mapping_for_printer", AsyncMock(return_value=[-1])),
        patch.object(scheduler, "_external_spool_only_mapping", AsyncMock(return_value=None)),
        # The AMS-less printer's verdict for a mapping that resolved nothing (#2771).
        patch.object(scheduler, "_unmappable_without_ams_message", AsyncMock(return_value="PLA Black not loaded")),
    ):
        r = await async_client.post(f"/api/v1/queue/{item.id}/start")
        assert r.status_code == 409, r.text
        assert r.json()["detail"]["code"] == "unmatched_filament"
        r = await async_client.post(f"/api/v1/queue/{item.id}/start?skip_filament_check=true")
        assert r.status_code == 200, r.text
        await db_session.refresh(item)
        stored_after_start = json.loads(item.ams_mapping)
        failure = await scheduler._ensure_ams_mapping(db_session, printer.id, item)

    assert stored_after_start != [-1], "Print anyway replaced the resolved mapping [254] by the unresolved [-1]"
    assert failure is None, f"Print anyway now ends in a failed job: {failure!r} (it printed on [254] before)"
