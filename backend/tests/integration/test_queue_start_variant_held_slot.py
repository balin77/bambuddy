"""The held-short deficit rows of a cross-model job name the slot as the To do
list does. An AMS-HT or external spool must not read "Slot 0", and a pooled
spool is one row with what its trays have together."""

from __future__ import annotations

import pytest

from backend.app.services.print_scheduler import scheduler
from backend.app.services.queue_todo import FilamentHold, ShortTray, TodoFilament
from backend.tests.integration import test_queue_todo_3615 as _t3615
from backend.tests.integration.test_queue_todo_3615 import (  # noqa: F401 - fixtures
    _auth,
    make_item,
)
from backend.tests.integration.test_queue_todo_actions_scoped import _idle
from backend.tests.integration.test_queue_todo_print_anyway_endpoints import (  # noqa: F401
    _quiet,
    _variant_job,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


@pytest.mark.parametrize("tray", [ShortTray(128, 0, 5.0), ShortTray(255, 0, 5.0)], ids=["ams_ht", "external"])
async def test_held_short_row_names_a_real_slot(async_client, printer_factory, make_item, db_session, tray):
    p1 = await printer_factory(name="X1C-1", model="X1C")
    helper = _t3615.TestTodoAccess()
    _admin, member = await helper._setup(async_client, ["queue:read_all", "queue:update_own", "queue:start_unreviewed"])
    j = await _variant_job(db_session, make_item, helper.member_id)
    short = TodoFilament("PLA", "#FF0000", "Red", short=True, short_trays=(tray,), required_grams=40.0)
    scheduler._filament_holds = {j.id: [FilamentHold(j.id, p1.id, "X1C", (short,))]}
    with _idle(p1.id):
        r = await async_client.post(f"/api/v1/queue/{j.id}/start", headers=_auth(member))
    assert r.status_code == 409, r.text
    rows = r.json()["detail"]["deficit"]
    # useStartQueueItem prints "Slot {slot_label or slot_id}: needs ..." for each row.
    assert [row["slot_label"] for row in rows] == [{128: "HT-A", 255: "Ext-L"}[tray.ams_id]], rows


async def test_held_short_pooled_spool_is_one_row(async_client, printer_factory, make_item, db_session):
    p1 = await printer_factory(name="X1C-1", model="X1C")
    helper = _t3615.TestTodoAccess()
    _admin, member = await helper._setup(async_client, ["queue:read_all", "queue:update_own", "queue:start_unreviewed"])
    j = await _variant_job(db_session, make_item, helper.member_id)
    trays = (ShortTray(0, 1, 12.0), ShortTray(0, 2, 13.0))
    short = TodoFilament("PLA", "#FF0000", "Red", short=True, short_trays=trays, required_grams=40.0)
    scheduler._filament_holds = {j.id: [FilamentHold(j.id, p1.id, "X1C", (short,))]}
    with _idle(p1.id):
        r = await async_client.post(f"/api/v1/queue/{j.id}/start", headers=_auth(member))
    assert r.status_code == 409, r.text
    rows = r.json()["detail"]["deficit"]
    assert [(row["slot_label"], row["remaining_grams"], row["required_grams"]) for row in rows] == [
        ("A2 + A3", 25.0, 40.0)
    ], rows
