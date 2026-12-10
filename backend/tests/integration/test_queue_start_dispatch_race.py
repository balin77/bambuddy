"""Start on a chosen printer ("Print anyway") racing the scheduler's dispatch.

POST /queue/{id}/start?printer_id=A checks ``dispatching_at`` once (in
``_ensure_model_job_can_take``), then awaits the cost, the budget and the
filament checks before it commits ``printer_id = A``. PATCH re-reads the
dispatch claim right before it writes (#2615), and so must start. When the
scheduler assigns the job to printer B and claims it for dispatch inside that
window, start must not overwrite ``printer_id`` with A while the upload goes to
B: the row and the print would split.

Expected: 409 and the row left as the scheduler wrote it.
"""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import patch

import pytest
from sqlalchemy import update

from backend.app.models.print_queue import PrintQueueItem
from backend.tests.integration.test_queue_print_anyway_3659 import _model_job
from backend.tests.integration.test_queue_start_on_printer import _start, two_printers  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_start_on_printer_does_not_overwrite_a_dispatch_claimed_meanwhile(async_client, db_session, two_printers):
    left, right, archive = two_printers
    item = await _model_job(db_session, archive.id)

    async def scheduler_claims_meanwhile(*_args, **_kwargs):
        # The scheduler's pass: model job assigned to the right printer and claimed for upload.
        await db_session.execute(
            update(PrintQueueItem)
            .where(PrintQueueItem.id == item.id)
            .values(printer_id=right.id, dispatching_at=datetime.now(timezone.utc))
        )
        await db_session.commit()

    with patch("backend.app.api.routes.print_queue.validate_print_budget", scheduler_claims_meanwhile):
        response = await _start(async_client, item.id, left.id, skip=True)

    await db_session.refresh(item)
    assert item.dispatching_at is not None
    # The upload goes to the right printer: the row must still say so.
    assert item.printer_id == right.id, (response.status_code, item.printer_id)
    assert response.status_code == 409, response.text
