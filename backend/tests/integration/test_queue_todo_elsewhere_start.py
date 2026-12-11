"""Every Print anyway named via ``short_only_elsewhere`` is accepted
by POST /queue/{id}/start with that printer, or hidden where the route refuses."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.schemas.print_queue import QueueTodoResponse
from backend.app.services.bambu_mqtt import PrinterState
from backend.app.services.print_scheduler import scheduler
from backend.app.services.printer_manager import printer_manager
from backend.app.services.queue_todo import FilamentHold, PictureSlot, ShortTray, SlotHint, TodoFilament
from backend.tests.integration import test_queue_todo_3615 as base
from backend.tests.integration.test_queue_todo_3615 import URL, _auth, _only_entries, make_item  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

BLACK = ("PLA", "#000000", "Charcoal Black")
RED = ("PLA", "#C12E1F", "Red")
TEAL = ("PLA", "#3A8E8B", "Arctic Teal")
PERI = ("PLA", "#A3B5E0", "Pastel Periwinkle")
ORANGE = TodoFilament("PLA", "#FF8C00", "Orange")
YELLOW = TodoFilament("PLA", "#F4EE2A", "Yellow")
SHORT_RED = TodoFilament(*RED, short=True, short_trays=(ShortTray(0, 1, 5.0),), required_grams=40.0)


def _hint(pid):
    slots = tuple(
        PictureSlot(0, i, i, False, False, 5, None, f[0], f[1]) for i, f in enumerate((BLACK, RED, TEAL, PERI))
    )
    external = PictureSlot(255, 0, 254, False, True, None, None)
    return SlotHint(pid, "all_needed", picture=(*slots, external), needed=frozenset({0, 1, 2, 3}))


@pytest.fixture(autouse=True)
def _quiet():
    scheduler._filament_holds = {}
    scheduler._filament_priorities = {}
    scheduler._slot_hints = {}
    scheduler._prepare = {}
    scheduler._wake_failures = {}
    scheduler._sent_anyway = {}
    scheduler._reserved_for = {}
    scheduler._taken_printers = frozenset()
    with (
        patch("backend.app.api.routes.print_queue.ha_sensor_manager.blocked_printers", AsyncMock(return_value={})),
        patch(
            "backend.app.api.routes.print_queue.printer_manager.is_awaiting_plate_clear", MagicMock(return_value=False)
        ),
        patch.object(scheduler, "wake"),
        patch.object(scheduler, "mapping_for_print_anyway", AsyncMock(return_value=None)),
    ):
        yield
    scheduler._filament_holds = {}
    scheduler._slot_hints = {}
    scheduler._sent_anyway = {}
    scheduler._reserved_for = {}
    scheduler._taken_printers = frozenset()


def _states(idle, printing=()):
    def get(pid):
        if pid in idle:
            return PrinterState(connected=True, state="IDLE", raw_data={})
        if pid in printing:
            return PrinterState(connected=True, state="RUNNING", raw_data={})
        return None

    return patch.object(printer_manager, "get_status", get)


async def _setup(make_item, printer_factory):
    p = await printer_factory(name="PrinterP", model="X1C")
    q = await printer_factory(name="PrinterQ", model="X1C")
    a = await make_item(None, name="A", target_model="X1C")
    c = await make_item(p.id, name="C")
    b = await make_item(p.id, name="B")
    scheduler._filament_holds = {
        a.id: [FilamentHold(a.id, p.id, "X1C", (ORANGE,)), FilamentHold(a.id, q.id, "X1C", (SHORT_RED,))],
        c.id: [FilamentHold(c.id, p.id, None, (YELLOW,))],
        b.id: [FilamentHold(b.id, p.id, None, (SHORT_RED,))],
    }
    scheduler._slot_hints = {p.id: _hint(p.id)}
    return p, q, a, b, c


def _offered_on(body, jid):
    return {
        pid
        for e in _only_entries(body)
        for j in e["jobs"]
        if j["id"] == jid and j["can_start"]
        for pid in j["short_only_printer_ids"]
    }


async def _start(async_client, jid, pid, headers=None):
    return await async_client.post(
        f"/api/v1/queue/{jid}/start", params={"skip_filament_check": "true", "printer_id": pid}, headers=headers or {}
    )


async def test_named_other_printer_is_accepted(async_client, printer_factory, make_item):
    p, q, a, _b, _c = await _setup(make_item, printer_factory)
    with _states({p.id, q.id}):
        body = (await async_client.get(URL)).json()
        QueueTodoResponse.model_validate(body)
        assert q.id in _offered_on(body, a.id), body
        named = {x["id"] for e in _only_entries(body) for j in e["jobs"] for x in j.get("short_only_elsewhere", [])}
        assert q.id in named
        r = await _start(async_client, a.id, q.id)
    assert r.status_code == 200, r.text
    assert r.json()["printer_id"] == q.id


async def test_named_other_printer_printing_hidden_and_refused(async_client, printer_factory, make_item):
    p, q, a, _b, _c = await _setup(make_item, printer_factory)
    with _states({p.id}, printing={q.id}):
        body = (await async_client.get(URL)).json()
        QueueTodoResponse.model_validate(body)
        assert q.id not in _offered_on(body, a.id), body
        r = await _start(async_client, a.id, q.id)
    assert r.status_code == 409, r.text


async def test_named_other_printer_kept_for_another_job_hidden_and_refused(async_client, printer_factory, make_item):
    p, q, a, _b, _c = await _setup(make_item, printer_factory)
    k = await make_item(q.id, name="K")
    scheduler._reserved_for = {q.id: k.id}
    scheduler._taken_printers = frozenset({q.id})
    with _states({p.id, q.id}):
        body = (await async_client.get(URL)).json()
        QueueTodoResponse.model_validate(body)
        assert q.id not in _offered_on(body, a.id), body
        r = await _start(async_client, a.id, q.id)
    assert r.status_code == 409, r.text


async def test_named_other_printer_kept_for_the_job_itself_offered_and_accepted(
    async_client, printer_factory, make_item
):
    p, q, a, _b, _c = await _setup(make_item, printer_factory)
    scheduler._reserved_for = {q.id: a.id}
    scheduler._taken_printers = frozenset({q.id})
    with _states({p.id, q.id}):
        body = (await async_client.get(URL)).json()
        QueueTodoResponse.model_validate(body)
        assert q.id in _offered_on(body, a.id), body
        r = await _start(async_client, a.id, q.id)
    assert r.status_code == 200, r.text


async def test_named_other_printer_just_sent_another_job_hidden_and_refused(async_client, printer_factory, make_item):
    p, q, a, _b, _c = await _setup(make_item, printer_factory)
    k = await make_item(q.id, name="K")
    scheduler._sent_anyway = {q.id: (k.id, scheduler._pass_count)}
    with _states({p.id, q.id}):
        body = (await async_client.get(URL)).json()
        QueueTodoResponse.model_validate(body)
        assert q.id not in _offered_on(body, a.id), body
        r = await _start(async_client, a.id, q.id)
    assert r.status_code == 409, r.text


async def test_scoped_caller_never_sees_the_other_printers_name(async_client, printer_factory, make_item):
    p, q, a, _b, _c = await _setup(make_item, printer_factory)
    helper = base.TestTodoAccess()
    _admin, member = await helper._setup(async_client, ["queue:read_all", "queue:update_all"], printer_ids=[p.id])
    with _states({p.id, q.id}):
        resp = await async_client.get(URL, headers=_auth(member))
        assert resp.status_code == 200, resp.text
        body = resp.json()
        QueueTodoResponse.model_validate(body)
        assert "PrinterQ" not in resp.text, body
        assert q.id not in _offered_on(body, a.id)
        r = await _start(async_client, a.id, q.id, headers=_auth(member))
    assert r.status_code == 404, r.text
    # What the member is offered for A is accepted.
    for pid in _offered_on(body, a.id):
        with _states({p.id, q.id}):
            ok = await _start(async_client, a.id, pid, headers=_auth(member))
        assert ok.status_code == 200, ok.text
