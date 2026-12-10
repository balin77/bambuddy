""" "Print anyway" sent to a printer that began printing after the list was read.

GET /queue/todo hides "Print anyway" on a printing printer (4202790ee): the job
would be bound there and print on the short spool once the running print
ends. The list is a snapshot, and it is held while the "Insufficient
filament" question is open. POST /queue/{id}/start?printer_id=..&
skip_filament_check=true does not look at the printer's state, so a click on
a stale entry, or the confirmation of the question after the scheduler sent
another job to that printer, binds the job there with the filament check
switched off for good.

The start is refused (409) while the printer prints: nothing is bound and the
filament check stays on.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from backend.app.services.bambu_mqtt import PrinterState
from backend.app.services.printer_manager import printer_manager
from backend.tests.integration.test_queue_print_anyway_3659 import _model_job
from backend.tests.integration.test_queue_start_on_printer import _start, two_printers  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


def _printing(printer_id: int):
    real = printer_manager.get_status

    def status(pid):
        if pid == printer_id:
            return PrinterState(connected=True, state="RUNNING", raw_data={})
        return real(pid)

    return patch.object(printer_manager, "get_status", status)


async def test_print_anyway_on_a_model_job_is_refused_on_a_printing_printer(async_client, db_session, two_printers):
    left, _right, archive = two_printers
    item = await _model_job(db_session, archive.id)

    with _printing(left.id):
        response = await _start(async_client, item.id, left.id, skip=True)

    await db_session.refresh(item)
    # Expected: refused, nothing bound, the filament check still on.
    assert response.status_code >= 400, (response.status_code, item.printer_id, item.skip_filament_check)
    assert item.printer_id is None
    assert item.skip_filament_check is False
