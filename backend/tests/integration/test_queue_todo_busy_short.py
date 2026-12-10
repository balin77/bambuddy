"""GET /queue/todo offers no "Print anyway" on a printer that is printing.

A job held because a printer's spool is too short gets a load entry for that
printer whether it prints or not. "Print anyway" binds the job there, and while
the printer prints the job would only print on the short spool once the print
ends: it is offered only on a printer that is not printing.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from backend.app.services.bambu_mqtt import PrinterState
from backend.app.services.print_scheduler import scheduler
from backend.app.services.printer_manager import printer_manager
from backend.app.services.queue_todo import FilamentHold, ShortTray, TodoFilament
from backend.tests.integration.test_queue_todo_3615 import (  # noqa: F401 - fixtures
    URL,
    _only_entries,
    _quiet_scheduler_state,
    make_item,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

SHORT_PINK = TodoFilament(
    "PLA", "#F4A7B9", "Sakura Pink", short=True, short_trays=(ShortTray(0, 3, 0.0),), required_grams=260.0
)


def _serve(states: dict[int, str]):
    return patch.object(
        printer_manager,
        "get_status",
        lambda pid: PrinterState(connected=True, state=states[pid], raw_data={}) if pid in states else None,
    )


def _jobs(body):
    return [job for entry in _only_entries(body) if entry["kind"] == "load_filament" for job in entry["jobs"]]


class TestPrintAnywayOnAPrintingPrinter:
    async def test_a_pinned_job_on_a_printing_printer_has_a_load_entry_and_no_print_anyway(
        self, async_client, printer_factory, make_item
    ):
        a = await printer_factory(name="A1 rechts", model="A1")
        item = await make_item(a.id, name="BabyMushroom")
        scheduler._filament_holds = {item.id: [FilamentHold(item.id, a.id, None, (SHORT_PINK,))]}

        with _serve({a.id: "RUNNING"}):
            body = (await async_client.get(URL)).json()

        (job,) = _jobs(body)
        assert job["id"] == item.id
        assert (job["can_start"], job["short_only"], job["short_only_printer_ids"]) == (False, False, [])

    async def test_the_same_job_on_an_idle_printer_keeps_print_anyway(self, async_client, printer_factory, make_item):
        a = await printer_factory(name="A1 rechts", model="A1")
        item = await make_item(a.id, name="BabyMushroom")
        scheduler._filament_holds = {item.id: [FilamentHold(item.id, a.id, None, (SHORT_PINK,))]}

        with _serve({a.id: "IDLE"}):
            body = (await async_client.get(URL)).json()

        (job,) = _jobs(body)
        assert (job["can_start"], job["short_only"], job["short_only_printer_ids"]) == (True, True, [a.id])

    async def test_a_paused_print_counts_as_printing(self, async_client, printer_factory, make_item):
        a = await printer_factory(name="A1 rechts", model="A1")
        item = await make_item(a.id, name="BabyMushroom")
        scheduler._filament_holds = {item.id: [FilamentHold(item.id, a.id, None, (SHORT_PINK,))]}

        with _serve({a.id: "PAUSE"}):
            body = (await async_client.get(URL)).json()

        assert all(not job["can_start"] for job in _jobs(body))

    async def test_a_model_job_is_offered_on_its_idle_printer_only(self, async_client, printer_factory, make_item):
        a = await printer_factory(name="A1 Links", model="A1")
        b = await printer_factory(name="A1 rechts", model="A1")
        item = await make_item(None, name="BabyMushroom", target_model="A1")
        scheduler._filament_holds = {
            item.id: [
                FilamentHold(item.id, a.id, "A1", (SHORT_PINK,)),
                FilamentHold(item.id, b.id, "A1", (SHORT_PINK,)),
            ]
        }

        with _serve({a.id: "IDLE", b.id: "RUNNING"}):
            body = (await async_client.get(URL)).json()

        offered = {pid for job in _jobs(body) for pid in job["short_only_printer_ids"]}
        assert offered == {a.id}


class TestPrintAnywayOnATakenPrinter:
    async def test_a_printer_the_scheduler_kept_free_offers_no_print_anyway(
        self, async_client, printer_factory, make_item
    ):
        a = await printer_factory(name="A1 rechts", model="A1")
        item = await make_item(a.id, name="BabyMushroom")
        scheduler._filament_holds = {item.id: [FilamentHold(item.id, a.id, None, (SHORT_PINK,))]}

        with _serve({a.id: "IDLE"}), patch.object(scheduler, "_taken_printers", frozenset({a.id})):
            body = (await async_client.get(URL)).json()

        (job,) = _jobs(body)
        assert (job["can_start"], job["short_only_printer_ids"]) == (False, [])
