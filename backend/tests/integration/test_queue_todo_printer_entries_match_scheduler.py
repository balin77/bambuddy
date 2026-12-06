"""Printer-state entries list only the jobs the scheduler could send to that printer."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.core.printer_scope import PrinterScope
from backend.app.models.library import LibraryFile
from backend.app.models.print_queue import PrintQueueItem, PrintQueueVariant
from backend.app.services.print_scheduler import scheduler

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

URL = "/api/v1/queue/todo"


@pytest.fixture(autouse=True)
def _plate_clear_everywhere():
    scheduler._filament_holds = {}
    scheduler._slot_hints = {}
    scheduler._prepare = {}
    with (
        patch("backend.app.api.routes.print_queue.ha_sensor_manager.blocked_printers", AsyncMock(return_value={})),
        patch("backend.app.api.routes.print_queue.printer_manager.is_awaiting_plate_clear", lambda pid: True),
        patch("backend.app.services.plate_clear.applies", lambda pid, setting: True),
    ):
        yield


def _listed(body: dict) -> list[tuple[int, int]]:
    """(printer id, job id) of every plate clear entry."""
    return [
        (group["printer_id"], job["id"])
        for group in body["groups"]
        for entry in group["entries"]
        if entry["kind"] == "plate_clear"
        for job in entry["jobs"]
    ]


async def _library_file(db_session, *, trashed=False):
    lib = LibraryFile(
        filename="plate.3mf",
        file_path="/library/plate.3mf",
        file_size=10,
        file_type="3mf",
        deleted_at=datetime.now(timezone.utc) if trashed else None,
    )
    db_session.add(lib)
    await db_session.flush()
    return lib


async def _job(db_session, archive_factory, anchor_printer_id, **values):
    archive = await archive_factory(anchor_printer_id)
    values.setdefault("position", 1)
    item = PrintQueueItem(archive_id=archive.id, status="pending", **values)
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)
    return item


async def test_a_variant_whose_file_is_in_the_trash_does_not_make_its_model_a_candidate(
    async_client, printer_factory, db_session
):
    x1c = await printer_factory(name="X", model="X1C")
    p1s = await printer_factory(name="P", model="P1S")
    live = await _library_file(db_session)
    trashed = await _library_file(db_session, trashed=True)
    item = PrintQueueItem(status="pending", position=1, target_model="X1C")
    item.variants = [
        PrintQueueVariant(position=0, library_file_id=trashed.id, target_model="X1C"),
        PrintQueueVariant(position=1, library_file_id=live.id, target_model="P1S"),
    ]
    db_session.add(item)
    await db_session.commit()

    body = (await async_client.get(URL)).json()

    assert _listed(body) == [(p1s.id, item.id)]
    assert x1c.id not in {g["printer_id"] for g in body["groups"]}


async def test_a_job_set_to_start_later_is_not_listed_on_a_printer_entry(
    async_client, printer_factory, db_session, archive_factory
):
    a = await printer_factory(name="A")
    await _job(
        db_session,
        archive_factory,
        a.id,
        printer_id=a.id,
        scheduled_time=datetime.now(timezone.utc) + timedelta(days=1),
    )
    now = await _job(db_session, archive_factory, a.id, printer_id=a.id, position=2)

    body = (await async_client.get(URL)).json()

    assert _listed(body) == [(a.id, now.id)]


async def test_a_job_whose_time_has_come_is_listed(async_client, printer_factory, db_session, archive_factory):
    a = await printer_factory(name="A")
    due = await _job(
        db_session,
        archive_factory,
        a.id,
        printer_id=a.id,
        scheduled_time=datetime.now(timezone.utc) - timedelta(hours=1),
    )

    assert _listed((await async_client.get(URL)).json()) == [(a.id, due.id)]


async def test_a_pinned_job_whose_creator_lost_the_printer_is_not_listed(
    async_client, printer_factory, db_session, archive_factory
):
    a = await printer_factory(name="A")
    await _job(db_session, archive_factory, a.id, printer_id=a.id)

    with patch.object(scheduler, "_creator_printer_scope", AsyncMock(return_value=PrinterScope(frozenset()))):
        body = (await async_client.get(URL)).json()

    assert _listed(body) == []


async def test_a_pinned_job_whose_creator_keeps_the_printer_is_listed(
    async_client, printer_factory, db_session, archive_factory
):
    a = await printer_factory(name="A")
    item = await _job(db_session, archive_factory, a.id, printer_id=a.id)

    with patch.object(scheduler, "_creator_printer_scope", AsyncMock(return_value=PrinterScope(frozenset({a.id})))):
        body = (await async_client.get(URL)).json()

    assert _listed(body) == [(a.id, item.id)]
