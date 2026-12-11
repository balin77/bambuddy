"""A short-only job listed behind a closed load entry, through HTTP.

What GET /queue/todo now offers for it must be what POST /queue/{id}/start accepts
with the printer the list sends, and refused where the list hides the button.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.schemas.print_queue import QueueTodoResponse
from backend.app.services.print_scheduler import scheduler
from backend.app.services.queue_todo import FilamentHold, PictureSlot, ShortTray, SlotHint, TodoFilament
from backend.tests.integration.test_queue_todo_3615 import URL, _only_entries, make_item  # noqa: F401
from backend.tests.integration.test_queue_todo_actions_scoped import _idle

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

BLACK = ("PLA", "#000000", "Charcoal Black")
RED = ("PLA", "#C12E1F", "Red")
TEAL = ("PLA", "#3A8E8B", "Arctic Teal")
PERI = ("PLA", "#A3B5E0", "Pastel Periwinkle")
ORANGE = TodoFilament("PLA", "#FF8C00", "Orange")
YELLOW = TodoFilament("PLA", "#F4EE2A", "Yellow")
SHORT_RED = TodoFilament(*RED, short=True, short_trays=(ShortTray(0, 1, 5.0),), required_grams=40.0)


def _full_hint(pid):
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


def _listed(body, jid):
    return [j for e in _only_entries(body) for j in e["jobs"] if j["id"] == jid]


async def _three(make_item, pid, model):
    if model:
        return [await make_item(None, name=f"J{i}", target_model=model) for i in (1, 2, 3)]
    return [await make_item(pid, name=f"J{i}") for i in (1, 2, 3)]


@pytest.mark.parametrize("model", [None, "X1C"])
async def test_listed_short_only_job_starts_on_the_printer_the_list_sends(
    async_client, printer_factory, make_item, model
):
    p = await printer_factory(name="P", model="X1C")
    j1, j2, j3 = await _three(make_item, p.id, model)
    tag = model
    scheduler._filament_holds = {
        j1.id: [FilamentHold(j1.id, p.id, tag, (ORANGE,))],
        j2.id: [FilamentHold(j2.id, p.id, tag, (YELLOW,))],
        j3.id: [FilamentHold(j3.id, p.id, tag, (SHORT_RED,))],
    }
    scheduler._slot_hints = {p.id: _full_hint(p.id)}
    with _idle(p.id):
        body = (await async_client.get(URL)).json()
        QueueTodoResponse.model_validate(body)
        listed = _listed(body, j3.id)
        assert listed and listed[0]["can_start"] and listed[0]["short_only_printer_ids"] == [p.id], body
        # J1 and J2 are no Print anyway.
        assert all(not j["can_start"] for j in _listed(body, j1.id) + _listed(body, j2.id))
        ok = await async_client.post(
            f"/api/v1/queue/{j3.id}/start", params={"skip_filament_check": "true", "printer_id": p.id}
        )
    assert ok.status_code == 200, ok.text
    assert ok.json()["printer_id"] == p.id


@pytest.mark.parametrize("model", [None, "X1C"])
async def test_listed_short_only_job_hidden_and_refused_while_printer_kept_for_the_opener(
    async_client, printer_factory, make_item, model
):
    p = await printer_factory(name="P", model="X1C")
    j1, j2, j3 = await _three(make_item, p.id, model)
    scheduler._filament_holds = {
        j1.id: [FilamentHold(j1.id, p.id, model, (ORANGE,))],
        j2.id: [FilamentHold(j2.id, p.id, model, (YELLOW,))],
        j3.id: [FilamentHold(j3.id, p.id, model, (SHORT_RED,))],
    }
    scheduler._slot_hints = {p.id: _full_hint(p.id)}
    scheduler._reserved_for = {p.id: j1.id}
    scheduler._taken_printers = frozenset({p.id})
    with _idle(p.id):
        body = (await async_client.get(URL)).json()
        QueueTodoResponse.model_validate(body)
        listed = _listed(body, j3.id)
        offered = [j for j in listed if j["can_start"] and p.id in j["short_only_printer_ids"]]
        refused = await async_client.post(
            f"/api/v1/queue/{j3.id}/start", params={"skip_filament_check": "true", "printer_id": p.id}
        )
    assert refused.status_code == 409, refused.text
    assert not offered, body
    # No unbound Print anyway either: J1 (queued first) keeps P, J3 has no other printer.
    unbound = [j for j in listed if j["can_start"] and j["short_only"] and not j["short_only_printer_ids"]]
    if unbound:
        ok = await async_client.post(f"/api/v1/queue/{j3.id}/start", params={"skip_filament_check": "true"})
        assert ok.status_code == 200, ok.text
