"""A staged short model job is not moved to a printer whose last print failed.

The model branch passes such a printer over. Moving the job there would let
the fixed-printer branch skip it as "Previous print failed or was aborted",
though it only waited for a spool.
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_model_filament_short_3137 import (  # noqa: F401
    _add_item,
    _get_item,
    _run,
    queue_db,
)


@pytest.mark.asyncio
async def test_release_does_not_skip_job_onto_a_printer_whose_last_print_failed(queue_db):
    # Printer 2's last print failed; printer 3 is fine but short; printer 1 holds the job (short).
    async with queue_db.session_maker() as db:
        db.add(
            PrintQueueItem(
                status="failed",
                position=0,
                printer_id=2,
                completed_at=datetime.now(timezone.utc),
            )
        )
        await db.commit()
    item_id = await _add_item(
        queue_db,
        printer_id=1,
        manual_start=True,
        filament_short=True,
        require_previous_success=True,
    )
    launched = MagicMock()

    await _run(queue_db, PrintScheduler(), short={1, 3}, launched=launched)

    item = await _get_item(queue_db, item_id)
    assert item.status == "pending", (item.status, item.printer_id, item.error_message)
