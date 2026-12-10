"""A job that lacks one filament and is short on another.

Print anyway resends Start with skip_filament_check=true, which skips both
questions, so the missing-filament answer names the short spool as well."""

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


async def _deficit(_db, item, *, printer_id=None, ams_mapping=None, require_known=False):
    return _short()


async def test_short_spool_is_told_after_missing_is_answered(
    async_client, db_session, printer_factory, archive_factory
):
    printer = await printer_factory(name="P1S left", model="P1S")
    archive = await archive_factory(printer.id)
    item = PrintQueueItem(
        printer_id=printer.id, archive_id=archive.id, status="pending", position=1, ams_mapping="[-1, 3]"
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    with (
        patch("backend.app.api.routes.print_queue.compute_deficit_for_queue_item", side_effect=_deficit),
        patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", side_effect=_deficit),
        patch.object(scheduler, "missing_filament_for_start", AsyncMock(return_value=["PETG Red"])),
    ):
        r = await async_client.post(f"/api/v1/queue/{item.id}/start")
        assert r.status_code == 409
        assert r.json()["detail"]["code"] == "unmatched_filament"
        # What useStartQueueItem sends when the user confirms the missing-filament dialog.
        r2 = await async_client.post(f"/api/v1/queue/{item.id}/start", params={"skip_filament_check": "true"})
        told_short = r2.status_code == 409 and r2.json()["detail"].get("code") == "insufficient_filament"
        told_in_first = "deficit" in r.json()["detail"]
        assert told_short or told_in_first, (
            "Released after only the missing filament was asked; the short spool (505 g needed, 196 g left) "
            "was never told"
        )
