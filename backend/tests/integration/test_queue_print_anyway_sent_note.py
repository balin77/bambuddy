"""The start route's note of a printer a job was sent to with Print anyway."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import scheduler
from backend.tests.integration.test_queue_print_anyway_3659 import _model_job
from backend.tests.integration.test_queue_start_on_printer import _start, two_printers  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _pinned(db_session, printer_id, archive_id, position=1, **fields):
    item = PrintQueueItem(printer_id=printer_id, archive_id=archive_id, status="pending", position=position, **fields)
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)
    return item


async def test_claim_recheck_refusal_notes_nothing(async_client, db_session, two_printers):
    left, _right, archive = two_printers
    item = await _pinned(db_session, left.id, archive.id, dispatching_at=datetime.now(timezone.utc))
    r = await async_client.post(f"/api/v1/queue/{item.id}/start", params={"skip_filament_check": "true"})
    assert r.status_code == 409, r.text
    assert scheduler._sent_anyway == {}


async def test_same_job_twice_is_accepted(async_client, db_session, two_printers):
    left, _right, archive = two_printers
    job = await _model_job(db_session, archive.id)
    r1 = await _start(async_client, job.id, left.id, skip=True)
    assert r1.status_code == 200, r1.text
    r2 = await _start(async_client, job.id, left.id, skip=True)
    assert r2.status_code == 200, r2.text
    assert scheduler._sent_anyway[left.id][0] == job.id


async def test_pinned_queue_page_anyway_then_other_refused(async_client, db_session, two_printers):
    left, _right, archive = two_printers
    a = await _pinned(db_session, left.id, archive.id)
    b = await _pinned(db_session, left.id, archive.id, position=2)
    r1 = await async_client.post(f"/api/v1/queue/{a.id}/start", params={"skip_filament_check": "true"})
    assert r1.status_code == 200, r1.text
    assert scheduler._sent_anyway[left.id][0] == a.id
    r2 = await async_client.post(f"/api/v1/queue/{b.id}/start", params={"skip_filament_check": "true"})
    assert r2.status_code == 409, r2.text


async def test_model_job_queue_page_anyway_without_printer_notes_nothing(async_client, db_session, two_printers):
    _left, _right, archive = two_printers
    job = await _model_job(db_session, archive.id)
    r = await async_client.post(f"/api/v1/queue/{job.id}/start", params={"skip_filament_check": "true"})
    assert r.status_code == 200, r.text
    assert scheduler._sent_anyway == {}


async def test_staged_start_with_skip_overwrites_the_note(async_client, db_session, two_printers):
    """A staged job's Start with skip passes the busy check and replaces the first job's note."""
    left, _right, archive = two_printers
    a = await _pinned(db_session, left.id, archive.id)
    staged = await _pinned(db_session, left.id, archive.id, position=2, manual_start=True)
    assert (
        await async_client.post(f"/api/v1/queue/{a.id}/start", params={"skip_filament_check": "true"})
    ).status_code == 200
    r = await async_client.post(f"/api/v1/queue/{staged.id}/start", params={"skip_filament_check": "true"})
    # By design a staged Start only queues; recorded here for the report.
    assert r.status_code == 200, r.text
    assert scheduler._sent_anyway[left.id][0] == staged.id


async def test_job_created_with_skip_is_not_seen_before_the_pass(async_client, db_session, two_printers):
    """A job queued with skip (PrintModal's Print anyway at add) is not noted: a second Print anyway is accepted."""
    left, _right, archive = two_printers
    await _pinned(db_session, left.id, archive.id, skip_filament_check=True)
    other = await _model_job(db_session, archive.id, position=2)
    r = await _start(async_client, other.id, left.id, skip=True)
    # Not noted by the start route: accepted until the next pass sees the job.
    assert r.status_code == 200, r.text


async def test_delete_of_noted_job_frees_the_printer(async_client, db_session, two_printers):
    left, _right, archive = two_printers
    a = await _pinned(db_session, left.id, archive.id)
    b = await _pinned(db_session, left.id, archive.id, position=2)
    assert (
        await async_client.post(f"/api/v1/queue/{a.id}/start", params={"skip_filament_check": "true"})
    ).status_code == 200
    assert (await async_client.delete(f"/api/v1/queue/{a.id}")).status_code in (200, 204)
    assert left.id not in scheduler._sent_anyway  # forgotten with the job
    r = await async_client.post(f"/api/v1/queue/{b.id}/start", params={"skip_filament_check": "true"})
    assert r.status_code == 200, r.text
