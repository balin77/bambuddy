"""A job whose library file is in the trash: the To do entry and the queue row flag."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from backend.app.models.library import LibraryFile
from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import scheduler

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


@pytest.fixture(autouse=True)
def _quiet_scheduler_state():
    scheduler._filament_holds = {}
    scheduler._slot_hints = {}
    scheduler._prepare = {}
    yield
    scheduler._filament_holds = {}
    scheduler._slot_hints = {}
    scheduler._prepare = {}


async def _library_job(db_session, printer_id, *, trashed):
    lib = LibraryFile(
        filename="plate.3mf",
        file_path="/library/plate.3mf",
        file_size=10,
        file_type="3mf",
        deleted_at=datetime.now(timezone.utc) if trashed else None,
    )
    db_session.add(lib)
    await db_session.flush()
    item = PrintQueueItem(library_file_id=lib.id, printer_id=printer_id, status="pending", position=1)
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)
    return item


async def test_todo_lists_a_trashed_job_and_counts_it(async_client, printer_factory, db_session):
    printer = await printer_factory(name="A")
    item = await _library_job(db_session, printer.id, trashed=True)
    body = (await async_client.get("/api/v1/queue/todo")).json()
    assert body["count"] == 1
    (group,) = body["groups"]
    assert group["printer_id"] == printer.id
    (entry,) = group["entries"]
    assert entry["kind"] == "source_trashed"
    assert [j["id"] for j in entry["jobs"]] == [item.id]


async def test_a_file_that_is_not_trashed_is_no_entry(async_client, printer_factory, db_session):
    printer = await printer_factory(name="A")
    await _library_job(db_session, printer.id, trashed=False)
    assert (await async_client.get("/api/v1/queue/todo")).json() == {"count": 0, "groups": []}


@pytest.mark.parametrize("trashed", [True, False])
async def test_the_queue_row_says_whether_its_file_is_trashed(async_client, printer_factory, db_session, trashed):
    printer = await printer_factory(name="A")
    item = await _library_job(db_session, printer.id, trashed=trashed)
    rows = (await async_client.get("/api/v1/queue/")).json()
    (row,) = [r for r in rows if r["id"] == item.id]
    assert row["library_file_trashed"] is trashed
