"""Start binding a model job drops a mapping made for another printer.

A model job dispatched to printer A got A's mapping ([2], Red PLA there); the
upload was refused and the job went back to the pool (_release_model_assignment
keeps ams_mapping). Start with printer_id binds it to B, where tray 2 holds PLA
in another colour, which the fit check accepts (type only). The job is asked
on B's fresh match ([0]) and released on it, as the scheduler's model branch
does when it assigns a printer.
"""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import scheduler

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_bound_model_job_drops_mapping_made_for_another_printer(
    async_client, db_session, printer_factory, archive_factory
):
    a = await printer_factory(name="P1S A", model="P1S")
    b = await printer_factory(name="P1S B", model="P1S")
    archive = await archive_factory(a.id)
    item = PrintQueueItem(
        printer_id=None,
        target_model="P1S",
        archive_id=archive.id,
        status="pending",
        position=1,
        ams_mapping=json.dumps([2]),  # left from the refused dispatch to A
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    fits = AsyncMock(return_value=None)  # tray 2 on B: PLA, other colour -> fits by type
    fresh = AsyncMock(return_value=[0])  # B's own match: Red PLA in tray 0
    with (
        patch("backend.app.services.print_scheduler.printer_manager.is_connected", return_value=True),
        patch.object(scheduler, "_stored_mapping_conflict", fits),
        patch.object(scheduler, "_fill_unresolved_slots", AsyncMock(return_value=None)),
        patch.object(scheduler, "_compute_ams_mapping_for_printer", fresh),
    ):
        r = await async_client.post(f"/api/v1/queue/{item.id}/start?skip_filament_check=true&printer_id={b.id}")
        assert r.status_code == 200, r.text
        await db_session.refresh(item)
        assert item.printer_id == b.id
        await scheduler._ensure_ams_mapping(db_session, b.id, item)

    assert json.loads(item.ams_mapping) == [0], (
        f"dispatch on B sends {item.ams_mapping}, the mapping made for printer A, "
        "unchecked under Print anyway; B's own match is [0]"
    )
