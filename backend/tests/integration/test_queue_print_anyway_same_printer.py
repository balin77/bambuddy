"""Print anyway on a model job already bound to that printer is remembered.

A model job can sit on a printer from an earlier start that found no
deficit. Print anyway there names the same printer; released to the pool
later (upload refused, plate changer empty), the job must lose the skip so
it cannot start on another printer's short spool without asking.
"""

from __future__ import annotations

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import scheduler
from backend.tests.integration.test_queue_print_anyway_3659 import _model_job

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_print_anyway_on_already_bound_model_job_is_tracked(
    async_client, db_session, printer_factory, archive_factory
):
    left = await printer_factory(name="P1S left", model="P1S")
    await printer_factory(name="P1S right", model="P1S")
    archive = await archive_factory(left.id)
    # Bound to the left printer by an earlier start (no deficit then): no skip.
    item = await _model_job(db_session, archive.id, printer_id=left.id)
    scheduler._bound_at_start.pop(item.id, None)

    r = await async_client.post(
        f"/api/v1/queue/{item.id}/start", params={"printer_id": left.id, "skip_filament_check": "true"}
    )
    assert r.status_code == 200, r.text
    await db_session.refresh(item)
    assert item.printer_id == left.id and item.skip_filament_check is True

    released = await scheduler._release_model_assignment(db_session, item, left.id)
    assert released
    row = await db_session.get(PrintQueueItem, item.id, populate_existing=True)
    assert row.printer_id is None
    assert row.skip_filament_check is False, (
        "Print anyway given for the left printer goes back to the pool with the job"
    )
