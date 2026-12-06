"""An edit, start or removal drops the scheduler's old hold of the job at once."""

from __future__ import annotations

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import scheduler
from backend.app.services.queue_todo import FilamentHold, TodoFilament

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

RED = TodoFilament("PLA", "#FF0000", "Red")


@pytest.fixture(autouse=True)
def _quiet_scheduler_state():
    scheduler._filament_holds = {}
    scheduler._slot_hints = {}
    scheduler._prepare = {}
    yield
    scheduler._filament_holds = {}
    scheduler._slot_hints = {}
    scheduler._prepare = {}


@pytest.fixture
async def held_job(db_session, printer_factory, archive_factory):
    a = await printer_factory(name="A")
    b = await printer_factory(name="B")
    archive = await archive_factory(a.id)
    item = PrintQueueItem(archive_id=archive.id, printer_id=a.id, status="pending", position=1)
    db_session.add(item)
    await db_session.commit()
    scheduler._filament_holds = {item.id: [FilamentHold(item.id, a.id, None, (RED,))]}
    return item, a, b


async def test_the_hold_is_listed_before_the_change(async_client, held_job):
    _item, a, _b = held_job
    body = (await async_client.get("/api/v1/queue/todo")).json()
    assert body["count"] == 1
    assert body["groups"][0]["printer_id"] == a.id


async def test_moving_a_job_drops_its_hold_on_the_old_printer(async_client, held_job):
    item, _a, b = held_job
    response = await async_client.patch(f"/api/v1/queue/{item.id}", json={"printer_id": b.id})
    assert response.status_code == 200
    assert (await async_client.get("/api/v1/queue/todo")).json() == {"count": 0, "groups": []}
    assert item.id not in scheduler.filament_holds_snapshot()


async def test_cancelling_a_job_drops_its_hold(async_client, held_job):
    item, _a, _b = held_job
    response = await async_client.post(f"/api/v1/queue/{item.id}/cancel")
    assert response.status_code == 200
    assert item.id not in scheduler.filament_holds_snapshot()


async def test_deleting_a_job_drops_its_hold(async_client, held_job):
    item, _a, _b = held_job
    response = await async_client.delete(f"/api/v1/queue/{item.id}")
    assert response.status_code == 200
    assert item.id not in scheduler.filament_holds_snapshot()
