"""A staged model job's Print anyway for a missing filament, and Resume from the To do list.

1. A model job bound to printer A and staged there because A lacks a filament.
   Start without a printer with Print anyway answers the question asked about
   A's trays: it is noted as bound at start, so when A's last print fails the
   job goes back to its model without the skip.
2. POST /queue/printer/{id}/resume wakes the scheduler, so the "Last print
   failed" entry goes and the jobs start without waiting for the next pass.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from backend.app.services.print_scheduler import scheduler
from backend.tests.integration.test_queue_print_anyway_3659 import _model_job

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_print_anyway_on_unmatched_staged_model_job_is_noted_for_its_printer(
    async_client, db_session, printer_factory, archive_factory
):
    a = await printer_factory(name="A", model="P1S")
    await printer_factory(name="B", model="P1S")
    archive = await archive_factory(a.id)
    item = await _model_job(
        db_session,
        archive.id,
        printer_id=a.id,
        manual_start=True,
        filament_short=False,
        require_previous_success=True,
        waiting_reason="A needs PETG Blue",
    )
    scheduler._bound_at_start.pop(item.id, None)

    r = await async_client.post(f"/api/v1/queue/{item.id}/start", params={"skip_filament_check": "true"})
    assert r.status_code == 200, r.text
    await db_session.refresh(item)
    assert item.skip_filament_check is True and item.printer_id == a.id
    assert scheduler._bound_at_start.get(item.id) == a.id, (
        "the Print anyway answered A's missing filament; released to the model it must not travel along"
    )


async def test_resume_from_todo_wakes_the_scheduler(async_client, printer_factory):
    a = await printer_factory(name="A", model="X1C")
    with patch.object(scheduler, "wake") as wake:
        r = await async_client.post(f"/api/v1/queue/printer/{a.id}/resume")
    assert r.status_code == 200, r.text
    assert wake.called, "the To do entry stays (and offers Resume again) until the next 30 s pass"
