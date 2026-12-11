"""GET /queue/todo with a large farm, and with stale scheduler state.

Counts SQL statements for 20 vs 200 pending jobs (no N+1), times the route,
and checks that reservations, Print anyway notes, holds, hints, prepare lines
and priorities naming a deleted printer or job do not break the response.
"""

from __future__ import annotations

import time
from unittest.mock import patch

import pytest
from sqlalchemy import delete, event

from backend.app.models.print_queue import PrintQueueItem
from backend.app.models.printer import Printer
from backend.app.services.bambu_mqtt import PrinterState
from backend.app.services.print_scheduler import scheduler
from backend.app.services.printer_manager import printer_manager
from backend.app.services.queue_todo import FilamentHold, PrepareEntry, ShortTray, TodoFilament
from backend.tests.integration.test_queue_todo_3615 import (  # noqa: F401 - fixtures
    URL,
    _only_entries,
    _quiet_scheduler_state,
    make_item,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

RED = TodoFilament("PLA", "#FF0000", "Red")
SHORT = TodoFilament("PLA", "#00FF00", "Green", short=True, short_trays=(ShortTray(0, 1, 5.0),), required_grams=50.0)


def _idle(ids):
    ids = set(ids)
    return patch.object(
        printer_manager,
        "get_status",
        lambda pid: PrinterState(connected=True, state="IDLE", raw_data={}) if pid in ids else None,
    )


async def _farm(printer_factory, make_item, n_printers, n_jobs):
    printers = [await printer_factory(name=f"P{i}", model="X1C") for i in range(n_printers)]
    items = []
    for i in range(n_jobs):
        if i % 2:
            items.append(await make_item(printers[i % n_printers].id, name=f"J{i}"))
        else:
            items.append(await make_item(None, name=f"J{i}", target_model="X1C"))
    holds = {}
    for i, item in enumerate(items):
        pid = printers[i % n_printers].id
        holds[item.id] = [FilamentHold(item.id, pid, None, (RED if i % 3 else SHORT,))]
    scheduler._filament_holds = holds
    return printers, items


async def _count(test_engine, client):
    counter = [0]

    def _on(*_a, **_k):
        counter[0] += 1

    event.listen(test_engine.sync_engine, "before_cursor_execute", _on)
    try:
        started = time.perf_counter()
        response = await client.get(URL)
        elapsed = time.perf_counter() - started
    finally:
        event.remove(test_engine.sync_engine, "before_cursor_execute", _on)
    assert response.status_code == 200, response.text
    return counter[0], elapsed, response.json()


class TestScale:
    async def test_query_count_does_not_grow_with_jobs(self, async_client, test_engine, printer_factory, make_item):
        printers, items = await _farm(printer_factory, make_item, 30, 20)
        with _idle(p.id for p in printers):
            small, t_small, _ = await _count(test_engine, async_client)
        # 180 more jobs on the same printers.
        for i in range(20, 200):
            if i % 2:
                items.append(await make_item(printers[i % 30].id, name=f"J{i}"))
            else:
                items.append(await make_item(None, name=f"J{i}", target_model="X1C"))
        scheduler._filament_holds = {
            item.id: [FilamentHold(item.id, printers[i % 30].id, None, (RED if i % 3 else SHORT,))]
            for i, item in enumerate(items)
        }
        # A reservation and a Print anyway note per few printers, as a busy farm has.
        scheduler._reserved_for = {printers[i].id: items[i * 6].id for i in range(10)}
        scheduler._sent_anyway = {printers[29 - i].id: (items[i * 7 + 1].id, scheduler._pass_count) for i in range(5)}
        try:
            with _idle(p.id for p in printers):
                large, t_large, body = await _count(test_engine, async_client)
        finally:
            scheduler._reserved_for = {}
            scheduler._sent_anyway = {}
        assert large <= small + 3, (small, large)
        assert t_large < 5.0


class TestStaleState:
    async def test_deleted_printer_and_job_in_scheduler_state(
        self, async_client, db_session, printer_factory, make_item
    ):
        a = await printer_factory(name="A", model="X1C")
        gone = await printer_factory(name="Gone", model="X1C")
        model_job = await make_item(None, name="Any", target_model="X1C")
        dead = await make_item(a.id, name="Dead")
        dead_id, gone_id = dead.id, gone.id
        scheduler._filament_holds = {
            model_job.id: [
                FilamentHold(model_job.id, a.id, None, (SHORT,)),
                FilamentHold(model_job.id, gone_id, None, (SHORT,)),
            ],
            dead_id: [FilamentHold(dead_id, a.id, None, (RED,))],
        }
        scheduler._filament_priorities = {dead_id: ("has_priority", None)}
        scheduler._prepare = {
            gone_id: (PrepareEntry(gone_id, model_job.id, 1, (RED,), None),),
            a.id: (PrepareEntry(a.id, dead_id, 1, (RED,), None), PrepareEntry(a.id, model_job.id, 2, (RED,), None)),
        }
        scheduler._reserved_for = {gone_id: dead_id}
        scheduler._sent_anyway = {gone_id: (dead_id, scheduler._pass_count)}
        await db_session.execute(delete(PrintQueueItem).where(PrintQueueItem.id == dead_id))
        await db_session.execute(delete(Printer).where(Printer.id == gone_id))
        await db_session.commit()
        try:
            with _idle([a.id]):
                response = await async_client.get(URL)
        finally:
            scheduler._reserved_for = {}
            scheduler._sent_anyway = {}
        assert response.status_code == 200, response.text
        body = response.json()
        text = str(body)
        assert "Dead" not in text and "Gone" not in text
        jobs = [j for e in _only_entries(body) for j in e["jobs"]]
        assert [j["id"] for j in jobs] == [model_job.id]
        prepare = [line for g in body["groups"] for line in g["prepare"]]
        assert [(line["job"]["id"], line["position"]) for line in prepare] in ([], [(model_job.id, 1)])
        # The deleted printer's reservation and Print anyway note keep nothing from the live one.
        assert jobs[0]["short_only"] is True


class TestHeavyModelHolds:
    async def test_model_jobs_held_on_every_printer(self, async_client, test_engine, printer_factory, make_item):
        printers = [await printer_factory(name=f"P{i}", model="X1C") for i in range(30)]
        items = [await make_item(None, name=f"J{i}", target_model="X1C") for i in range(200)]
        colours = [TodoFilament("PLA", f"#{i:02X}0000", f"C{i}") for i in range(20)]
        scheduler._filament_holds = {
            item.id: [
                FilamentHold(item.id, p.id, None, (colours[(i + j) % 20], SHORT if j % 4 == 0 else colours[i % 20]))
                for j, p in enumerate(printers)
            ]
            for i, item in enumerate(items)
        }
        scheduler._reserved_for = {printers[i].id: items[199 - i].id for i in range(5)}
        try:
            with _idle(p.id for p in printers):
                queries, elapsed, body = await _count(test_engine, async_client)
        finally:
            scheduler._reserved_for = {}
        assert elapsed < 5.0
