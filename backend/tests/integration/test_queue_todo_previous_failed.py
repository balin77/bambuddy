"""GET /queue/todo: a printer whose failed last print holds back model jobs.

It gets a "Last print failed" entry of its own, for the jobs the scheduler
noted it held back, whose Resume clears its gate.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from backend.app.services.print_scheduler import scheduler
from backend.tests.integration.test_queue_todo_3615 import (  # noqa: F401 - fixtures
    URL,
    _only_entries,
    _quiet_scheduler_state,
    make_item,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_entry_lists_the_jobs_the_failed_printer_held_back(async_client, printer_factory, make_item):
    a = await printer_factory(name="A", model="X1C")
    await printer_factory(name="B", model="X1C")
    held = await make_item(None, name="Held", target_model="X1C")
    await make_item(None, name="Other", target_model="X1C")
    with patch.object(scheduler, "gate_failed_snapshot", return_value={a.id: {held.id}}):
        body = (await async_client.get(URL)).json()
    group = next(g for g in body["groups"] if g["printer_id"] == a.id)
    entries = [e for e in group["entries"] if e["kind"] == "previous_failed"]
    assert len(entries) == 1
    assert [job["id"] for job in entries[0]["jobs"]] == [held.id]
    assert body["count"] >= 1


async def test_no_entry_without_a_waiting_job(async_client, printer_factory, make_item):
    a = await printer_factory(name="A", model="X1C")
    with patch.object(scheduler, "gate_failed_snapshot", return_value={a.id: {999}}):
        body = (await async_client.get(URL)).json()
    assert all(e["kind"] != "previous_failed" for e in _only_entries(body))


async def test_entry_order_follows_power_on_failed(async_client, printer_factory, make_item):
    a = await printer_factory(name="A", model="X1C")
    held = await make_item(None, name="Held", target_model="X1C")
    with (
        patch.object(scheduler, "gate_failed_snapshot", return_value={a.id: {held.id}}),
        patch.object(scheduler, "power_on_failed_printers", return_value={a.id}),
    ):
        body = (await async_client.get(URL)).json()
    group = next(g for g in body["groups"] if g["printer_id"] == a.id)
    kinds = [e["kind"] for e in group["entries"]]
    assert kinds.index("power_on_failed") < kinds.index("previous_failed")
