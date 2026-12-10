"""A pinned job without a stored mapping that is short on one slot and
lacks another filament altogether. Start asks about the missing filament
first: "Print anyway" for the short spool sets skip_filament_check, which
skips the missing-filament question as well, so it must not come first."""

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
            slot_id=2, ams_id=0, tray_id=0, filament_type="PLA", required_grams=505.0, remaining_grams=196.0
        )
    ]


async def _contract_deficit(_db, item, *, printer_id=None, ams_mapping=None, require_known=False):
    mapping = ams_mapping if ams_mapping is not None else item.ams_mapping
    return _short() if mapping else []


async def test_missing_filament_is_asked_before_print_anyway(
    async_client, db_session, printer_factory, archive_factory
):
    printer = await printer_factory(name="P1S left", model="P1S")
    archive = await archive_factory(printer.id)
    item = PrintQueueItem(printer_id=printer.id, archive_id=archive.id, status="pending", position=1, ams_mapping=None)
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    with (
        patch("backend.app.api.routes.print_queue.compute_deficit_for_queue_item", side_effect=_contract_deficit),
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", side_effect=_contract_deficit),
        # Slot 1 (PETG) has no tray on the printer: -1; slot 2 is mapped but short.
        patch.object(scheduler, "_compute_ams_mapping_for_printer", AsyncMock(return_value=[-1, 3])),
        patch.object(scheduler, "missing_filament_for_start", AsyncMock(return_value=["PETG Red"])),
    ):
        r = await async_client.post(f"/api/v1/queue/{item.id}/start")
        assert r.status_code == 409
        first = r.json()["detail"]
        if first.get("code") == "insufficient_filament":
            # The dialog's answer: Print anyway.
            r2 = await async_client.post(f"/api/v1/queue/{item.id}/start", params={"skip_filament_check": "true"})
            await db_session.refresh(item)
            assert not (r2.status_code == 200 and item.skip_filament_check), (
                "Job released with skip_filament_check after only the short spool was asked; "
                "the missing PETG was never told"
            )
