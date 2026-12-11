"""Start / Print anyway on a bound model job whose printer's last print failed,
and the Resume endpoints that let it go out."""

from __future__ import annotations

from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import scheduler
from backend.app.services.queue_todo import FilamentHold
from backend.tests.integration.test_queue_start_bind_failed_printer import _pass, _quiet  # noqa: F401
from backend.tests.integration.test_queue_todo_3615 import URL, _only_entries, make_item  # noqa: F401
from backend.tests.integration.test_queue_todo_actions_scoped import SHORT, _idle

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _staged_bound(printer_factory, make_item, two=True):
    a = await printer_factory(name="X1C-A", model="X1C")
    b = await printer_factory(name="X1C-B", model="X1C") if two else None
    await make_item(a.id, name="Failed", status="failed", completed_at=datetime.now(timezone.utc))
    # Staged by the deficit gate on A (short spool) before the failure there.
    j = await make_item(
        a.id,
        name="J",
        target_model="X1C",
        require_previous_success=True,
        manual_start=True,
        filament_short=True,
    )
    scheduler._filament_holds = {j.id: [FilamentHold(j.id, a.id, "X1C", (SHORT,))]}
    return a, b, j


async def test_staged_job_on_failed_printer_goes_back_to_its_model(
    async_client, printer_factory, make_item, db_session, test_engine
):
    """Staged on A for a short spool before A's print failed: the next pass sends
    it back to its model, so the list no longer asks to load A for it."""
    a, _b, j = await _staged_bound(printer_factory, make_item, two=False)
    await _pass(test_engine)
    await db_session.refresh(j)
    assert j.status == "pending" and j.printer_id is None and j.manual_start is False


async def test_print_anyway_own_printer_then_pass_releases_job_without_skip(
    async_client, printer_factory, make_item, db_session, test_engine
):
    """Start on its own printer (API only): the next pass sends it back to its model, without the skip."""
    a, _b, j = await _staged_bound(printer_factory, make_item, two=False)
    with _idle(a.id):
        r = await async_client.post(
            f"/api/v1/queue/{j.id}/start", params={"skip_filament_check": "true", "printer_id": a.id}
        )
    assert r.status_code == 200, r.text
    launched, skipped = await _pass(test_engine, sched=scheduler)
    await db_session.refresh(j)
    assert j.status == "pending" and j.printer_id is None and j.skip_filament_check is False
    launched2, _ = await _pass(test_engine)
    await db_session.refresh(j)
    assert launched2.call_count == 0 and "failed" in (j.waiting_reason or "").lower()


async def test_model_resume_then_pass_sends_the_job(async_client, printer_factory, make_item, db_session, test_engine):
    a, _b, j = await _staged_bound(printer_factory, make_item, two=False)
    j.manual_start = False
    j.filament_short = False
    j.printer_id = None
    await db_session.commit()
    scheduler._filament_holds = {}
    await _pass(test_engine)
    await db_session.refresh(j)
    r = await async_client.post("/api/v1/queue/model/X1C/resume")
    assert r.status_code == 200 and r.json()["acknowledged"] == 1, r.text
    launched, _ = await _pass(test_engine)
    await db_session.refresh(j)
    assert launched.call_count == 1 or j.printer_id == a.id


async def test_printer_resume_then_pass_sends_released_job(
    async_client, printer_factory, make_item, db_session, test_engine
):
    """Per-printer Resume (the printer card) also opens the gate for a model job sent back."""
    a, _b, j = await _staged_bound(printer_factory, make_item, two=False)
    j.manual_start = False
    j.filament_short = False
    await db_session.commit()
    scheduler._filament_holds = {}
    await _pass(test_engine)
    await db_session.refresh(j)
    assert j.printer_id is None and j.status == "pending", (j.printer_id, j.status)
    r = await async_client.post(f"/api/v1/queue/printer/{a.id}/resume")
    assert r.status_code == 200, r.text
    launched, _ = await _pass(test_engine)
    await db_session.refresh(j)
    assert launched.call_count == 1 or j.printer_id == a.id


async def test_staged_start_print_anyway_without_printer_drops_skip_after_release(
    async_client, printer_factory, make_item, db_session, test_engine
):
    """The To do 'Start' of a staged job sends no printer_id, but its question
    named A's spools: when the pass sends the job back to its model (A failed),
    the Print anyway given for them does not travel to B."""
    a, b, j = await _staged_bound(printer_factory, make_item, two=True)
    with _idle(a.id, b.id):
        r = await async_client.post(f"/api/v1/queue/{j.id}/start", params={"skip_filament_check": "true"})
    assert r.status_code == 200, r.text
    await _pass(test_engine, sched=scheduler)
    await db_session.refresh(j)
    assert j.printer_id is None
    assert j.skip_filament_check is False, "Print anyway given for A's spools travels to B"
