"""Print anyway on a pinned job held for a short spool before its mapping is stored.

Behind a plate wait the scheduler works out the mapping the job would get to
find its short spool, without storing it. The start route asks the same way,
so the first click asks for confirmation instead of releasing nothing.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.filament_deficit import FilamentDeficit
from backend.app.services.print_scheduler import scheduler

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


def _short() -> list[FilamentDeficit]:
    return [
        FilamentDeficit(
            slot_id=1, ams_id=0, tray_id=0, filament_type="PLA", required_grams=505.0, remaining_grams=196.0
        )
    ]


async def _contract_deficit(_db, item, *, printer_id=None, ams_mapping=None, require_known=False):
    # compute_deficit_for_queue_item's own contract: no mapping, no verdict.
    mapping = ams_mapping if ams_mapping is not None else item.ams_mapping
    return _short() if mapping else []


async def test_print_anyway_on_mapping_less_pinned_job_asks(async_client, db_session, printer_factory, archive_factory):
    printer = await printer_factory(name="P1S left", model="P1S")
    archive = await archive_factory(printer.id)
    item = PrintQueueItem(
        printer_id=printer.id,
        archive_id=archive.id,
        status="pending",
        position=1,
        ams_mapping=None,
        waiting_reason="Waiting for plate confirmation: P1S left",
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    # What the scheduler records for the To do list: short (it works the mapping out).
    with (
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", side_effect=_contract_deficit),
        patch.object(scheduler, "_deficit_on", AsyncMock(return_value=_short())),
    ):
        assert await scheduler._short_while_busy(db_session, item)

    with (
        patch("backend.app.api.routes.print_queue.compute_deficit_for_queue_item", side_effect=_contract_deficit),
        patch.object(scheduler, "missing_filament_for_start", AsyncMock(return_value=None)),
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", side_effect=_contract_deficit),
        patch.object(scheduler, "_compute_ams_mapping_for_printer", AsyncMock(return_value=[3])),
    ):
        r = await async_client.post(f"/api/v1/queue/{item.id}/start", params={"printer_id": printer.id})

    await db_session.refresh(item)
    assert r.status_code == 409, (
        f"Print anyway answered {r.status_code} without asking; skip_filament_check={item.skip_filament_check}"
    )
