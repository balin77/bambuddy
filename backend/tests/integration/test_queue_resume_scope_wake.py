"""Resume routes and the previous_failed entry stay in the caller's printer scope."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import select

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import scheduler
from backend.tests.integration.test_queue_todo_3615 import (  # noqa: F401 - fixtures
    URL,
    TestTodoAccess,
    _auth,
    _only_entries,
    make_item,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


@pytest.fixture(autouse=True)
def _quiet():
    with patch("backend.app.api.routes.print_queue.ha_sensor_manager.blocked_printers", AsyncMock(return_value={})):
        yield


async def _member(async_client, permissions, printer_ids):
    helper = TestTodoAccess()
    admin, member = await helper._setup(async_client, permissions, printer_ids)
    return admin, member


async def test_resume_scope(async_client, printer_factory, make_item, db_session):
    a = await printer_factory(name="A", model="X1C")
    b = await printer_factory(name="B", model="X1C")
    fa = await make_item(a.id, name="FA", status="failed")
    fb = await make_item(b.id, name="FB", status="failed")
    held = await make_item(None, name="Held", target_model="X1C")
    a_id, b_id = a.id, b.id
    fa_id, fb_id, held_id = fa.id, fb.id, held.id
    _, member = await _member(async_client, ["queue:read_all", "queue:update_all"], [a.id])

    with patch.object(scheduler, "wake") as wake:
        out = await async_client.post(f"/api/v1/queue/printer/{b.id}/resume", headers=_auth(member))
        assert out.status_code in (403, 404), out.text
        assert not wake.called
        model = await async_client.post("/api/v1/queue/model/X1C/resume", headers=_auth(member))
        assert model.status_code == 200, model.text
        assert model.json() == {"acknowledged": 1, "printers": 1}
        assert wake.call_count == 1

    db_session.expire_all()
    acked = {
        row.id: row.gate_acknowledged
        for row in (
            await db_session.execute(select(PrintQueueItem).where(PrintQueueItem.id.in_([fa_id, fb_id])))
        ).scalars()
    }
    assert acked == {fa_id: True, fb_id: False}

    with patch.object(scheduler, "gate_failed_snapshot", return_value={a_id: {held_id}, b_id: {held_id}}):
        body = (await async_client.get(URL, headers=_auth(member))).json()
    pids = [g["printer_id"] for g in body["groups"] for e in g["entries"] if e["kind"] == "previous_failed"]
    assert pids == [a_id]


async def test_resume_without_update_all_refused_no_wake(async_client, printer_factory, make_item):
    a = await printer_factory(name="A", model="X1C")
    _, member = await _member(async_client, ["queue:read_all", "queue:update_own"], None)
    with patch.object(scheduler, "wake") as wake:
        r1 = await async_client.post(f"/api/v1/queue/printer/{a.id}/resume", headers=_auth(member))
        r2 = await async_client.post("/api/v1/queue/model/X1C/resume", headers=_auth(member))
    assert r1.status_code == 403 and r2.status_code == 403
    assert not wake.called
