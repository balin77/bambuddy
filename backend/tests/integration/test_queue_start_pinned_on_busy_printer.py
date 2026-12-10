"""Print anyway from the queue page on a pinned job whose printer prints now.

The queue row sends POST /queue/{id}/start?skip_filament_check=true without
printer_id. It is refused as the To do list's start on that printer is, or a
row read before the printer started would let the job print on the short
spool once the running print ends.
"""

from __future__ import annotations

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.tests.integration.test_queue_start_on_busy_printer import _printing
from backend.tests.integration.test_queue_start_on_printer import two_printers  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_queue_row_print_anyway_on_pinned_job_while_its_printer_prints(async_client, db_session, two_printers):
    left, _right, archive = two_printers
    item = PrintQueueItem(
        printer_id=left.id,
        archive_id=archive.id,
        status="pending",
        position=1,
        waiting_reason="Waiting for filament: PLA (20 g left, needs 300 g)",
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)

    with _printing(left.id):
        response = await async_client.post(f"/api/v1/queue/{item.id}/start", params={"skip_filament_check": "true"})

    await db_session.refresh(item)
    # Same answer as the To do list's start with printer_id: refused, the check stays on.
    assert response.status_code >= 400, (response.status_code, item.skip_filament_check)
    assert item.skip_filament_check is False
