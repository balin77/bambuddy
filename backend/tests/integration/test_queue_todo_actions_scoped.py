"""The To do list's actions end to end, with auth on.

Each action is called as a user with only some permissions and a printer
scope, then the list is read again: refused where the list would not offer it,
and the entry it came from is gone on the next GET once it went through.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.bambu_mqtt import PrinterState
from backend.app.services.print_scheduler import scheduler
from backend.app.services.printer_manager import printer_manager
from backend.app.services.queue_todo import FilamentHold, ShortTray, TodoFilament
from backend.tests.integration.test_queue_todo_3615 import (  # noqa: F401 - fixtures
    URL,
    TestTodoAccess,
    _auth,
    _only_entries,
    make_item,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

SHORT = TodoFilament("PLA", "#FF0000", "Red", short=True, short_trays=(ShortTray(0, 0, 5.0),), required_grams=40.0)


@pytest.fixture(autouse=True)
def _quiet():
    scheduler._filament_holds = {}
    scheduler._filament_priorities = {}
    scheduler._slot_hints = {}
    scheduler._prepare = {}
    scheduler._wake_failures = {}
    scheduler._sent_anyway = {}
    saved = set(printer_manager._awaiting_plate_clear)
    with (
        patch("backend.app.api.routes.print_queue.ha_sensor_manager.blocked_printers", AsyncMock(return_value={})),
        patch.object(printer_manager, "_persist_awaiting_plate_clear", MagicMock(), create=True),
        patch.object(scheduler, "wake"),
    ):
        yield
    printer_manager._awaiting_plate_clear = saved
    scheduler._filament_holds = {}
    scheduler._sent_anyway = {}


def _idle(*pids):
    return patch.object(
        printer_manager,
        "get_status",
        lambda pid: PrinterState(connected=True, state="IDLE", raw_data={}) if pid in pids else None,
    )


async def _member(async_client, permissions, printer_ids=None):
    helper = TestTodoAccess()
    admin, member = await helper._setup(async_client, permissions, printer_ids)
    return admin, member, helper.member_id


def _kinds(body, printer_id=None):
    return [
        (g["printer_id"], e["kind"])
        for g in body["groups"]
        for e in g["entries"]
        if printer_id is None or g["printer_id"] == printer_id
    ]


class TestPlateClearAndRefill:
    async def test_clear_plate_in_scope_drops_the_entry_out_of_scope_refused(
        self, async_client, printer_factory, make_item
    ):
        a = await printer_factory(name="A")
        b = await printer_factory(name="B")
        _, member, mid = await _member(async_client, ["queue:read_all", "printers:clear_plate"], [a.id])
        await make_item(a.id, created_by_id=mid)
        await make_item(b.id, created_by_id=mid)
        printer_manager._awaiting_plate_clear.update({a.id, b.id})
        with (
            _idle(a.id, b.id),
            patch("backend.app.api.routes.settings.get_setting", AsyncMock(return_value="true")),
            patch.object(
                printer_manager,
                "set_awaiting_plate_clear",
                lambda pid, v: printer_manager._awaiting_plate_clear.discard(pid),
            ),
        ):
            body = (await async_client.get(URL, headers=_auth(member))).json()
            assert _kinds(body) == [(a.id, "plate_clear")]
            refused = await async_client.post(f"/api/v1/printers/{b.id}/clear-plate", headers=_auth(member))
            assert refused.status_code in (403, 404)
            assert b.id in printer_manager._awaiting_plate_clear
            ok = await async_client.post(f"/api/v1/printers/{a.id}/clear-plate", headers=_auth(member))
            assert ok.status_code == 200, ok.text
            body = (await async_client.get(URL, headers=_auth(member))).json()
        assert _kinds(body) == []

    async def test_refill_drops_the_plate_changer_entry(self, async_client, printer_factory, make_item):
        a = await printer_factory(name="A", plate_capacity=3, plates_remaining=0)
        _, member, mid = await _member(async_client, ["queue:read_all", "printers:clear_plate"], [a.id])
        await make_item(a.id, created_by_id=mid)
        with _idle(a.id), patch("backend.app.api.routes.printers.ws_manager.send_printer_plates_changed", AsyncMock()):
            assert _kinds((await async_client.get(URL, headers=_auth(member))).json()) == [
                (a.id, "plate_changer_empty")
            ]
            ok = await async_client.post(f"/api/v1/printers/{a.id}/refill-plates", headers=_auth(member))
            assert ok.status_code == 200, ok.text
            assert _kinds((await async_client.get(URL, headers=_auth(member))).json()) == []

    async def test_refill_without_clear_plate_permission_is_refused(self, async_client, printer_factory, make_item):
        a = await printer_factory(name="A", plate_capacity=3, plates_remaining=0)
        _, member, mid = await _member(async_client, ["queue:read_all"], [a.id])
        await make_item(a.id, created_by_id=mid)
        refused = await async_client.post(f"/api/v1/printers/{a.id}/refill-plates", headers=_auth(member))
        assert refused.status_code == 403


class TestStartAndPrintAnyway:
    async def test_start_own_staged_job_drops_the_entry(self, async_client, printer_factory, make_item):
        a = await printer_factory(name="A")
        perms = ["queue:read_all", "queue:update_own", "queue:start_unreviewed"]
        _, member, mid = await _member(async_client, perms, [a.id])
        item = await make_item(a.id, manual_start=True, created_by_id=mid)
        with _idle(a.id):
            (entry,) = _only_entries((await async_client.get(URL, headers=_auth(member))).json())
            assert entry["kind"] == "start_staged" and entry["jobs"][0]["can_start"] is True
            ok = await async_client.post(f"/api/v1/queue/{item.id}/start", headers=_auth(member))
            assert ok.status_code == 200, ok.text
            assert _only_entries((await async_client.get(URL, headers=_auth(member))).json()) == []

    async def test_someone_elses_staged_job_is_not_offered_and_refused(self, async_client, printer_factory, make_item):
        a = await printer_factory(name="A")
        perms = ["queue:read_all", "queue:update_own", "queue:start_unreviewed"]
        admin, member, _ = await _member(async_client, perms, [a.id])
        other = await TestTodoAccess._add_user(async_client, admin, "other")
        item = await make_item(a.id, manual_start=True, created_by_id=other)
        with _idle(a.id):
            (entry,) = _only_entries((await async_client.get(URL, headers=_auth(member))).json())
            assert entry["jobs"][0]["can_start"] is False
            refused = await async_client.post(f"/api/v1/queue/{item.id}/start", headers=_auth(member))
        assert refused.status_code == 403

    async def test_print_anyway_pinned_drops_the_load_entry_and_notes_the_printer(
        self, async_client, printer_factory, make_item, db_session
    ):
        a = await printer_factory(name="A")
        perms = ["queue:read_all", "queue:update_own", "queue:start_unreviewed"]
        _, member, mid = await _member(async_client, perms, [a.id])
        item = await make_item(a.id, created_by_id=mid)
        scheduler._filament_holds = {item.id: [FilamentHold(item.id, a.id, None, (SHORT,))]}
        with _idle(a.id), patch.object(scheduler, "mapping_for_print_anyway", AsyncMock(return_value=None)):
            (entry,) = _only_entries((await async_client.get(URL, headers=_auth(member))).json())
            job = entry["jobs"][0]
            assert (job["can_start"], job["short_only_printer_ids"]) == (True, [a.id])
            ok = await async_client.post(
                f"/api/v1/queue/{item.id}/start",
                params={"skip_filament_check": "true", "printer_id": a.id},
                headers=_auth(member),
            )
            assert ok.status_code == 200, ok.text
            assert _only_entries((await async_client.get(URL, headers=_auth(member))).json()) == []
        assert scheduler._sent_anyway.get(a.id, (None,))[0] == item.id
        await db_session.refresh(item)
        assert item.skip_filament_check is True

    async def test_print_anyway_on_a_printer_outside_the_scope_is_404_and_leaves_the_job(
        self, async_client, printer_factory, make_item, db_session
    ):
        a = await printer_factory(name="A", model="A1")
        b = await printer_factory(name="B", model="A1")
        perms = ["queue:read_all", "queue:update_all"]
        _, member, mid = await _member(async_client, perms, [a.id])
        item = await make_item(None, target_model="A1", created_by_id=mid)
        scheduler._filament_holds = {
            item.id: [FilamentHold(item.id, a.id, "A1", (SHORT,)), FilamentHold(item.id, b.id, "A1", (SHORT,))]
        }
        with _idle(a.id, b.id):
            body = (await async_client.get(URL, headers=_auth(member))).json()
            offered = {p for e in _only_entries(body) for j in e["jobs"] for p in j["short_only_printer_ids"]}
            assert offered == {a.id}
            refused = await async_client.post(
                f"/api/v1/queue/{item.id}/start",
                params={"skip_filament_check": "true", "printer_id": b.id},
                headers=_auth(member),
            )
        assert refused.status_code == 404
        await db_session.refresh(item)
        assert (item.printer_id, item.skip_filament_check) == (None, False)


class TestEditAndAssign:
    async def test_patch_to_a_printer_outside_the_scope_is_refused(self, async_client, printer_factory, make_item):
        a = await printer_factory(name="A")
        b = await printer_factory(name="B")
        _, member, mid = await _member(async_client, ["queue:read_all", "queue:update_own"], [a.id])
        item = await make_item(a.id, created_by_id=mid)
        refused = await async_client.patch(f"/api/v1/queue/{item.id}", json={"printer_id": b.id}, headers=_auth(member))
        assert refused.status_code in (403, 404)

    async def test_patch_drops_the_jobs_hold_until_the_next_pass(self, async_client, printer_factory, make_item):
        a = await printer_factory(name="A")
        _, member, mid = await _member(async_client, ["queue:read_all", "queue:update_own"], [a.id])
        item = await make_item(a.id, created_by_id=mid)
        scheduler._filament_holds = {item.id: [FilamentHold(item.id, a.id, None, (SHORT,))]}
        with _idle(a.id):
            assert _kinds((await async_client.get(URL, headers=_auth(member))).json()) == [(a.id, "load_filament")]
            ok = await async_client.patch(
                f"/api/v1/queue/{item.id}", json={"require_previous_success": True}, headers=_auth(member)
            )
            assert ok.status_code == 200, ok.text
            assert _kinds((await async_client.get(URL, headers=_auth(member))).json()) == []

    async def test_assign_on_a_printer_outside_the_scope_is_refused(self, async_client, printer_factory, db_session):
        from backend.app.models.spool import Spool

        a = await printer_factory(name="A")
        b = await printer_factory(name="B")
        _, member, _ = await _member(async_client, ["inventory:update", "inventory:read"], [a.id])
        spool = Spool(material="PLA", rgba="FF0000FF", label_weight=1000)
        db_session.add(spool)
        await db_session.commit()
        refused = await async_client.post(
            "/api/v1/inventory/assignments",
            json={"spool_id": spool.id, "printer_id": b.id, "ams_id": 0, "tray_id": 0},
            headers=_auth(member),
        )
        assert refused.status_code in (403, 404)
        with _idle(a.id):
            ok = await async_client.post(
                "/api/v1/inventory/assignments",
                json={"spool_id": spool.id, "printer_id": a.id, "ams_id": 0, "tray_id": 0},
                headers=_auth(member),
            )
        assert ok.status_code == 200, ok.text
        assert scheduler.wake.called

    async def test_paused_resume_outside_the_scope_is_refused(self, async_client, printer_factory):
        a = await printer_factory(name="A")
        b = await printer_factory(name="B")
        _, member, _ = await _member(async_client, ["queue:read_all", "printers:pause_resume"], [a.id])
        client = MagicMock()
        with patch.object(printer_manager, "get_client", return_value=client):
            refused = await async_client.post(f"/api/v1/printers/{b.id}/print/resume", headers=_auth(member))
        assert refused.status_code in (403, 404)
        assert not client.resume_print.called
