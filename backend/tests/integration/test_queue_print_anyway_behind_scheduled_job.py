"""Print anyway is not refused for a job on the printer that will not go first.

A job pinned to the printer with the filament check skipped and scheduled for
tomorrow does not take the printer: the To do list offers Print anyway for the
short job on that idle printer, and the start is accepted.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import scheduler
from backend.app.services.queue_todo import FilamentHold, TodoFilament
from backend.tests.integration.test_queue_print_anyway_3659 import _model_job
from backend.tests.integration.test_queue_start_on_printer import _start, two_printers  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

SHORT = TodoFilament("PLA", "#FF0000", "Red", short=True, required_grams=505.0)


async def test_print_anyway_offered_and_refused_behind_a_job_scheduled_for_tomorrow(
    async_client, db_session, two_printers
):
    left, _right, archive = two_printers
    tomorrow = PrintQueueItem(
        printer_id=left.id,
        archive_id=archive.id,
        status="pending",
        position=5,
        # Queued with an acknowledged deficit / substituted material: skip set at creation.
        skip_filament_check=True,
        scheduled_time=datetime.now(timezone.utc) + timedelta(days=1),
    )
    db_session.add(tomorrow)
    await db_session.commit()
    short_job = await _model_job(db_session, archive.id, position=1)

    before = scheduler._filament_holds
    scheduler._filament_holds = {short_job.id: [FilamentHold(short_job.id, left.id, "P1S", (SHORT,))]}
    try:
        todo = await async_client.get("/api/v1/queue/todo")
    finally:
        scheduler._filament_holds = before
    assert todo.status_code == 200, todo.text
    jobs = [j for g in todo.json()["groups"] for e in g["entries"] for j in e["jobs"] if j["id"] == short_job.id]
    # The list offers Print anyway on the idle printer...
    assert jobs and jobs[0]["short_only_printer_ids"] == [left.id] and jobs[0]["can_start"] is True

    response = await _start(async_client, short_job.id, left.id, skip=True)
    # ...and the start should be accepted: the job scheduled for tomorrow does not go first.
    assert response.status_code == 200, response.text
