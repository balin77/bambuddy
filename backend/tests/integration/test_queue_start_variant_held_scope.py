"""Print anyway of a cross-model job (#671) at the start route, against the To do list."""

from __future__ import annotations

import pytest

from backend.app.services.print_scheduler import scheduler
from backend.app.services.queue_todo import FilamentHold, ShortTray, TodoFilament
from backend.tests.integration import test_queue_todo_3615 as _t3615
from backend.tests.integration.test_queue_todo_3615 import (  # noqa: F401 - fixtures
    URL,
    _auth,
    make_item,
)
from backend.tests.integration.test_queue_todo_actions_scoped import _idle
from backend.tests.integration.test_queue_todo_print_anyway_endpoints import (  # noqa: F401
    _quiet,
    _unbound_offered,
    _variant_job,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

PERMS = ["queue:read_all", "queue:update_all", "queue:start_unreviewed", "printers:read"]


def _short(*trays, need=40.0):
    return TodoFilament("PLA", "#FF0000", "Red", short=True, short_trays=tuple(trays), required_grams=need)


async def test_rows_name_only_printers_in_the_callers_scope(async_client, printer_factory, make_item, db_session):
    """Another user's variant job, short on a seen and an unseen printer: the
    question names only the seen one, and the list leaks neither."""
    p1 = await printer_factory(name="Seen-X1C", model="X1C")
    p2 = await printer_factory(name="Hidden-X1C", model="X1C")
    helper = _t3615.TestTodoAccess()
    admin, member = await helper._setup(async_client, PERMS, [p1.id])
    other = await helper._add_user(async_client, admin, "other")
    j = await _variant_job(db_session, make_item, other)
    scheduler._filament_holds = {
        j.id: [
            FilamentHold(j.id, p1.id, "X1C", (_short(ShortTray(0, 0, 5.0)),)),
            FilamentHold(j.id, p2.id, "X1C", (_short(ShortTray(0, 1, 7.0)),)),
        ]
    }
    with _idle(p1.id, p2.id):
        body = (await async_client.get(URL, headers=_auth(member))).json()
        r = await async_client.post(f"/api/v1/queue/{j.id}/start", headers=_auth(member))
    assert "Hidden-X1C" not in str(body)
    assert r.status_code == 409, r.text
    assert "Hidden-X1C" not in r.text
    rows = r.json()["detail"]["deficit"]
    assert [(row["printer_name"], row["slot_label"], row["remaining_grams"]) for row in rows] == [
        ("Seen-X1C", "A1", 5.0)
    ]


async def test_pooled_spool_with_an_unknown_amount_reads_unknown(async_client, printer_factory, make_item, db_session):
    p1 = await printer_factory(name="X1C-1", model="X1C")
    helper = _t3615.TestTodoAccess()
    _admin, member = await helper._setup(async_client, PERMS)
    j = await _variant_job(db_session, make_item, helper.member_id)
    held = _short(ShortTray(0, 1, 12.0), ShortTray(0, 2, None), need=None)
    scheduler._filament_holds = {j.id: [FilamentHold(j.id, p1.id, "X1C", (held,))]}
    with _idle(p1.id):
        r = await async_client.post(f"/api/v1/queue/{j.id}/start", headers=_auth(member))
    assert r.status_code == 409, r.text
    row = r.json()["detail"]["deficit"][0]
    assert (row["slot_label"], row["remaining_grams"], row["required_grams"]) == ("A2 + A3", None, None)


async def test_a_lacking_printer_is_neither_offered_nor_asked(async_client, printer_factory, make_item, db_session):
    """Short on one printer, lacking the colour on another: no Print anyway in
    the list, and Start asks nothing (the job is not released with a skip)."""
    p1 = await printer_factory(name="X1C-1", model="X1C")
    p2 = await printer_factory(name="X1C-2", model="X1C")
    helper = _t3615.TestTodoAccess()
    _admin, member = await helper._setup(async_client, PERMS)
    j = await _variant_job(db_session, make_item, helper.member_id)
    lacking = TodoFilament("PLA", "#00FF00", "Green")
    scheduler._filament_holds = {
        j.id: [
            FilamentHold(j.id, p1.id, "X1C", (_short(ShortTray(0, 0, 5.0)),)),
            FilamentHold(j.id, p2.id, "X1C", (lacking,)),
        ]
    }
    with _idle(p1.id, p2.id):
        body = (await async_client.get(URL, headers=_auth(member))).json()
        r = await async_client.post(f"/api/v1/queue/{j.id}/start", headers=_auth(member))
    assert not _unbound_offered(body, j.id)
    assert r.status_code == 200, r.text
    await db_session.refresh(j)
    assert not j.skip_filament_check
