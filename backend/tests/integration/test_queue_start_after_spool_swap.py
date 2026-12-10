"""Start after the short spool was swapped, before the next pass, is not answered with the old deficit."""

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


async def test_start_after_spool_swap_reads_live_not_memo(async_client, db_session, printer_factory, archive_factory):
    printer = await printer_factory(name="P1S left", model="P1S")
    archive = await archive_factory(printer.id)
    item = PrintQueueItem(
        printer_id=printer.id,
        archive_id=archive.id,
        status="pending",
        position=1,
        ams_mapping=None,
        manual_start=True,
        waiting_reason="Waiting for plate confirmation: P1S left",
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    # The last pass memoised the job short on its printer.
    key = scheduler._unmatched_key(item, printer.id)
    scheduler._deficit_memo[key] = _short()
    try:
        # The user has since loaded a full spool: every live check says "fine".
        with (
            patch("backend.app.api.routes.print_queue.compute_deficit_for_queue_item", AsyncMock(return_value=[])),
            patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", AsyncMock(return_value=[])),
            patch.object(scheduler, "_compute_ams_mapping_for_printer", AsyncMock(return_value=[0])),
            patch.object(scheduler, "missing_filament_for_start", AsyncMock(return_value=None)),
        ):
            r = await async_client.post(f"/api/v1/queue/{item.id}/start")
    finally:
        scheduler._deficit_memo.pop(key, None)

    assert r.status_code == 200, f"Start answered {r.status_code} from a stale memo: {r.text}"
