"""An edit of a job sent with Print anyway keeps its printer noted for it.

The job still goes there with the check skipped, so another job's Print anyway
there is refused until the next pass, as after Start.
"""

from __future__ import annotations

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import scheduler
from backend.tests.integration.test_queue_start_on_printer import two_printers  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _pinned(db_session, printer_id, archive_id, position=1, **fields):
    item = PrintQueueItem(printer_id=printer_id, archive_id=archive_id, status="pending", position=position, **fields)
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)
    return item


async def test_edit_of_noted_job_then_other_print_anyway(async_client, db_session, two_printers):
    left, _right, archive = two_printers
    a = await _pinned(db_session, left.id, archive.id)
    b = await _pinned(db_session, left.id, archive.id, position=2)
    r1 = await async_client.post(f"/api/v1/queue/{a.id}/start", params={"skip_filament_check": "true"})
    assert r1.status_code == 200, r1.text
    r = await async_client.patch(f"/api/v1/queue/{a.id}", json={"timelapse": True})
    assert r.status_code == 200, r.text
    await db_session.refresh(a)
    assert a.skip_filament_check and a.printer_id == left.id  # still goes there unchecked
    r2 = await async_client.post(f"/api/v1/queue/{b.id}/start", params={"skip_filament_check": "true"})
    # Recorded: accepted (note dropped by the edit) until the next pass.
    assert r2.status_code == 409, r2.text
