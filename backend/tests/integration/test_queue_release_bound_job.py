"""A model job bound by "Print anyway" and then handed back to the pool.

``_release_model_assignment`` (upload refused #3210/#3409, plate changer ran out
during dispatch #3575) hands the job back as an "Any <model>" job. The "Print
anyway" given for the printer it leaves must not go with it, or the next pass
sends it to any printer of the model whose spool is short.
"""

from __future__ import annotations

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import scheduler
from backend.tests.integration.test_queue_print_anyway_3659 import _model_job

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_release_of_print_anyway_binding_does_not_keep_skip(
    async_client, db_session, printer_factory, archive_factory
):
    left = await printer_factory(name="P1S left", model="P1S")
    right = await printer_factory(name="P1S right", model="P1S")
    archive = await archive_factory(left.id)
    item = await _model_job(db_session, archive.id)

    r = await async_client.post(
        f"/api/v1/queue/{item.id}/start", params={"printer_id": left.id, "skip_filament_check": "true"}
    )
    assert r.status_code == 200, r.text

    await db_session.refresh(item)
    assert item.printer_id == left.id and item.skip_filament_check is True

    # The upload to the left printer is refused: the job goes back to the pool.
    released = await scheduler._release_model_assignment(db_session, item, left.id)
    assert released
    row = await db_session.get(PrintQueueItem, item.id, populate_existing=True)
    assert row.printer_id is None
    # The user said "print anyway" for the short spool on the left printer only.
    # Back in the pool the job must not carry that answer to the right one.
    assert row.skip_filament_check is False, (
        "released model job keeps skip_filament_check=True: it will start on "
        f"printer {right.id} with a short spool nobody accepted"
    )


async def test_user_binding_after_earlier_match_drops_skip_on_release(
    async_client, db_session, printer_factory, archive_factory
):
    left = await printer_factory(name="P1S left", model="P1S")
    right = await printer_factory(name="P1S right", model="P1S")
    archive = await archive_factory(left.id)
    item = await _model_job(db_session, archive.id)

    # An earlier pass may have matched it to the right printer; the user binds it to the left one.
    r = await async_client.post(
        f"/api/v1/queue/{item.id}/start", params={"printer_id": left.id, "skip_filament_check": "true"}
    )
    assert r.status_code == 200, r.text

    released = await scheduler._release_model_assignment(db_session, item, left.id)
    assert released
    row = await db_session.get(PrintQueueItem, item.id, populate_existing=True)
    assert row.printer_id is None
    assert row.skip_filament_check is False, (
        "the Print anyway given for the left printer goes back to the pool with the job"
    )
