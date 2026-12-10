"""Print anyway on the printer the scheduler keeps free for this very job.

A pinned job past the maximum wait (loaded filament first, #3587) has its printer
kept free for it. That printer is taken for every other start, but
POST /queue/{id}/start?printer_id=<its printer>&skip_filament_check=true for the
job it waits for must still go through.
"""

from __future__ import annotations

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import scheduler
from backend.tests.integration.test_queue_start_on_printer import _start, two_printers  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _pinned(db_session, printer_id, archive_id, position):
    item = PrintQueueItem(
        printer_id=printer_id,
        archive_id=archive_id,
        status="pending",
        position=position,
        waiting_reason="Waiting for filament: PLA (40 g left, needs 120 g) · has priority",
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)
    return item


async def test_print_anyway_on_own_reserved_printer(async_client, db_session, two_printers):
    left, _right, archive = two_printers
    item = await _pinned(db_session, left.id, archive.id, 1)

    taken, kept = scheduler._taken_printers, scheduler._reserved_for
    # What the last pass left: the printer kept free for this job (reserve_for_filament_wait).
    scheduler._taken_printers = frozenset({left.id})
    scheduler._reserved_for = {left.id: item.id}
    try:
        response = await _start(async_client, item.id, left.id, skip=True)
    finally:
        scheduler._taken_printers, scheduler._reserved_for = taken, kept

    assert response.status_code == 200, response.text


async def test_print_anyway_on_a_printer_kept_for_another_job(async_client, db_session, two_printers):
    left, _right, archive = two_printers
    first = await _pinned(db_session, left.id, archive.id, 1)
    second = await _pinned(db_session, left.id, archive.id, 2)

    taken, kept = scheduler._taken_printers, scheduler._reserved_for
    scheduler._taken_printers = frozenset({left.id})
    scheduler._reserved_for = {left.id: first.id}
    try:
        response = await _start(async_client, second.id, left.id, skip=True)
    finally:
        scheduler._taken_printers, scheduler._reserved_for = taken, kept

    assert response.status_code == 409, response.text
