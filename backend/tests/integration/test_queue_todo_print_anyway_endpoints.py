"""What GET /queue/todo offers for Print anyway against what POST /queue/{id}/start accepts.

Real HTTP routes, auth on.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.models.library import LibraryFile
from backend.app.models.print_queue import PrintQueueVariant
from backend.app.services.print_scheduler import scheduler
from backend.app.services.queue_todo import FilamentHold
from backend.tests.integration import test_queue_todo_3615 as _t3615
from backend.tests.integration.test_queue_todo_3615 import (  # noqa: F401 - fixtures
    URL,
    _auth,
    _only_entries,
    make_item,
)
from backend.tests.integration.test_queue_todo_actions_scoped import SHORT, _idle

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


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
    scheduler._sent_anyway = {}
    scheduler._reserved_for = {}
    scheduler._taken_printers = frozenset()


async def _variant_job(db_session, make_item, created_by_id):
    item = await make_item(None, name="J", target_model="X1C", created_by_id=created_by_id)
    lib = LibraryFile(
        filename="j.gcode.3mf",
        file_path="/library/j.gcode.3mf",
        file_size=10,
        file_type="gcode.3mf",
        file_metadata={"sliced_for_model": "X1C"},
    )
    db_session.add(lib)
    await db_session.flush()
    db_session.add(PrintQueueVariant(queue_item_id=item.id, position=0, library_file_id=lib.id, target_model="X1C"))
    await db_session.commit()
    return item


def _unbound_offered(body, jid):
    return any(
        j["id"] == jid and j["can_start"] and j["short_only"] and not j["short_only_printer_ids"]
        for e in _only_entries(body)
        for j in e["jobs"]
    )


@pytest.mark.parametrize("read", ["queue:read_all", "queue:read_own"])
async def test_unbound_anyway_behind_someone_elses_kept_job(async_client, printer_factory, make_item, db_session, read):
    """K (another user's, queued first) keeps X1C-1; J (#671, the member's, queued after) is short on 1 and 2.

    K is reserved first in the pass, so J started without a printer is safe:
    offered to a reader of all jobs. A user who reads only their own jobs does not see K,
    and K is then taken as queued after J: the button is hidden although the route accepts it.
    """
    p1 = await printer_factory(name="X1C-1", model="X1C")
    p2 = await printer_factory(name="X1C-2", model="X1C")
    helper = _t3615.TestTodoAccess()
    admin, member = await helper._setup(async_client, [read, "queue:update_own", "queue:start_unreviewed"])
    other = await _t3615.TestTodoAccess._add_user(async_client, admin, "other")
    k = await make_item(p1.id, name="K", created_by_id=other)
    j = await _variant_job(db_session, make_item, helper.member_id)
    scheduler._filament_holds = {
        k.id: [FilamentHold(k.id, p1.id, None, (SHORT,))],
        # K is looked at first and keeps X1C-1: J's pass finds only X1C-2 short.
        j.id: [FilamentHold(j.id, p2.id, "X1C", (SHORT,))],
    }
    scheduler._reserved_for = {p1.id: k.id}
    scheduler._taken_printers = frozenset({p1.id})
    with _idle(p1.id, p2.id):
        body = (await async_client.get(URL, headers=_auth(member))).json()
        offered = _unbound_offered(body, j.id)
        ok = await async_client.post(
            f"/api/v1/queue/{j.id}/start", params={"skip_filament_check": "true"}, headers=_auth(member)
        )
    assert ok.status_code == 200, ok.text
    assert offered, body


async def test_unbound_anyway_behind_a_kept_job_on_an_unseen_printer(
    async_client, printer_factory, make_item, db_session
):
    """Member limited to X1C-2 with queue:update_all; K pinned to X1C-1 (unseen) queued first keeps it.

    J (#671, created by an unlimited user) could reach X1C-1, but K is reserved
    first: J started without a printer is safe. K is not in the member's list,
    so it is taken as queued after J (kept_away) and the button is hidden.
    """
    p1 = await printer_factory(name="X1C-1", model="X1C")
    p2 = await printer_factory(name="X1C-2", model="X1C")
    helper = _t3615.TestTodoAccess()
    admin, member = await helper._setup(
        async_client, ["queue:read_all", "queue:update_all", "queue:start_unreviewed"], [p2.id]
    )
    other = await _t3615.TestTodoAccess._add_user(async_client, admin, "other")
    k = await make_item(p1.id, name="K", created_by_id=other)
    j = await _variant_job(db_session, make_item, other)
    scheduler._filament_holds = {
        k.id: [FilamentHold(k.id, p1.id, None, (SHORT,))],
        # K is looked at first and keeps X1C-1: J's pass finds only X1C-2 short.
        j.id: [FilamentHold(j.id, p2.id, "X1C", (SHORT,))],
    }
    scheduler._reserved_for = {p1.id: k.id}
    scheduler._taken_printers = frozenset({p1.id})
    with _idle(p1.id, p2.id):
        body = (await async_client.get(URL, headers=_auth(member))).json()
        offered = _unbound_offered(body, j.id)
        ok = await async_client.post(
            f"/api/v1/queue/{j.id}/start", params={"skip_filament_check": "true"}, headers=_auth(member)
        )
    assert ok.status_code == 200, ok.text
    assert offered, body


async def test_bound_anyway_for_any_model_job_lands_on_the_offered_printer(
    async_client, printer_factory, make_item, db_session
):
    """Any-model job short on X1C-1 and X1C-2, X1C-1 kept for K: offered on X1C-2 only;
    a press there binds it to X1C-2; a press on X1C-1 is refused (409)."""
    p1 = await printer_factory(name="X1C-1", model="X1C")
    p2 = await printer_factory(name="X1C-2", model="X1C")
    helper = _t3615.TestTodoAccess()
    admin, member = await helper._setup(async_client, ["queue:read_all", "queue:update_own", "queue:start_unreviewed"])
    other = await _t3615.TestTodoAccess._add_user(async_client, admin, "other")
    k = await make_item(p1.id, name="K", created_by_id=other)
    j = await make_item(None, name="J", target_model="X1C", created_by_id=helper.member_id)
    scheduler._filament_holds = {
        k.id: [FilamentHold(k.id, p1.id, None, (SHORT,))],
        j.id: [FilamentHold(j.id, p1.id, "X1C", (SHORT,)), FilamentHold(j.id, p2.id, "X1C", (SHORT,))],
    }
    scheduler._reserved_for = {p1.id: k.id}
    scheduler._taken_printers = frozenset({p1.id})
    with _idle(p1.id, p2.id):
        body = (await async_client.get(URL, headers=_auth(member))).json()
        offered = {
            p for e in _only_entries(body) for jb in e["jobs"] if jb["id"] == j.id for p in jb["short_only_printer_ids"]
        }
        assert offered == {p2.id}, body
        assert not _unbound_offered(body, j.id)
        refused = await async_client.post(
            f"/api/v1/queue/{j.id}/start",
            params={"skip_filament_check": "true", "printer_id": p1.id},
            headers=_auth(member),
        )
        assert refused.status_code == 409, refused.text
        ok = await async_client.post(
            f"/api/v1/queue/{j.id}/start",
            params={"skip_filament_check": "true", "printer_id": p2.id},
            headers=_auth(member),
        )
    assert ok.status_code == 200, ok.text
    await db_session.refresh(j)
    assert (j.printer_id, j.skip_filament_check) == (p2.id, True)


async def _key(async_client, admin, printer_ids):
    created = await async_client.post(
        "/api/v1/api-keys/", headers=_auth(admin), json={"name": "k", "printer_ids": printer_ids}
    )
    assert created.status_code in (200, 201), created.text
    return {"X-API-Key": created.json()["key"]}


async def test_limited_api_key_pinned_offered_and_accepted_model_hidden_and_refused(
    async_client, printer_factory, make_item, db_session
):
    p1 = await printer_factory(name="X1C-1", model="X1C")
    p2 = await printer_factory(name="X1C-2", model="X1C")
    helper = _t3615.TestTodoAccess()
    admin, _member = await helper._setup(async_client, ["queue:read_all"])
    key = await _key(async_client, admin, [p1.id])
    pinned = await make_item(p1.id, name="P")
    out = await make_item(p2.id, name="Out")
    model = await make_item(None, name="M", target_model="X1C")
    scheduler._filament_holds = {
        pinned.id: [FilamentHold(pinned.id, p1.id, None, (SHORT,))],
        out.id: [FilamentHold(out.id, p2.id, None, (SHORT,))],
        model.id: [FilamentHold(model.id, p1.id, "X1C", (SHORT,)), FilamentHold(model.id, p2.id, "X1C", (SHORT,))],
    }
    with _idle(p1.id, p2.id):
        r = await async_client.get(URL, headers=key)
        assert r.status_code == 200, r.text
        body = r.json()
        jobs = {jb["id"]: jb for e in _only_entries(body) for jb in e["jobs"]}
        assert out.id not in jobs
        assert jobs[pinned.id]["can_start"] and jobs[pinned.id]["short_only_printer_ids"] == [p1.id], jobs
        if model.id in jobs:
            assert not jobs[model.id]["can_start"], jobs[model.id]
        refused = await async_client.post(
            f"/api/v1/queue/{model.id}/start",
            params={"skip_filament_check": "true", "printer_id": p1.id},
            headers=key,
        )
        assert refused.status_code == 400, refused.text
        refused_out = await async_client.post(
            f"/api/v1/queue/{out.id}/start", params={"skip_filament_check": "true"}, headers=key
        )
        assert refused_out.status_code == 404, refused_out.text
        ok = await async_client.post(
            f"/api/v1/queue/{pinned.id}/start",
            params={"skip_filament_check": "true", "printer_id": p1.id},
            headers=key,
        )
    assert ok.status_code == 200, ok.text
    await db_session.refresh(pinned)
    assert (pinned.printer_id, pinned.skip_filament_check) == (p1.id, True)


async def test_update_own_only_sees_print_anyway_only_on_own_jobs(async_client, printer_factory, make_item, db_session):
    p1 = await printer_factory(name="X1C-1", model="X1C")
    helper = _t3615.TestTodoAccess()
    admin, member = await helper._setup(async_client, ["queue:read_all", "queue:update_own", "queue:start_unreviewed"])
    other = await _t3615.TestTodoAccess._add_user(async_client, admin, "other")
    mine = await make_item(p1.id, name="Mine", created_by_id=helper.member_id)
    theirs = await make_item(p1.id, name="Theirs", created_by_id=other)
    unowned = await make_item(p1.id, name="VP")
    scheduler._filament_holds = {i.id: [FilamentHold(i.id, p1.id, None, (SHORT,))] for i in (mine, theirs, unowned)}
    with _idle(p1.id):
        body = (await async_client.get(URL, headers=_auth(member))).json()
        jobs = {jb["id"]: jb for e in _only_entries(body) for jb in e["jobs"]}
        assert jobs[mine.id]["can_start"] and jobs[unowned.id]["can_start"], jobs
        assert not jobs[theirs.id]["can_start"], jobs
        refused = await async_client.post(
            f"/api/v1/queue/{theirs.id}/start",
            params={"skip_filament_check": "true", "printer_id": p1.id},
            headers=_auth(member),
        )
        assert refused.status_code == 403
        ok = await async_client.post(
            f"/api/v1/queue/{unowned.id}/start",
            params={"skip_filament_check": "true", "printer_id": p1.id},
            headers=_auth(member),
        )
        assert ok.status_code == 200, ok.text
        # The printer is now noted for the unowned job: a second Print anyway there is refused,
        # and the list no longer offers it.
        body = (await async_client.get(URL, headers=_auth(member))).json()
        jobs = {jb["id"]: jb for e in _only_entries(body) for jb in e["jobs"]}
        second = await async_client.post(
            f"/api/v1/queue/{mine.id}/start",
            params={"skip_filament_check": "true", "printer_id": p1.id},
            headers=_auth(member),
        )
    assert second.status_code == 409, second.text
    assert not (jobs.get(mine.id) or {}).get("short_only_printer_ids"), jobs
    await db_session.refresh(unowned)
    assert unowned.created_by_id == helper.member_id


async def test_unbound_anyway_offered_beside_a_printer_just_sent_a_later_job(
    async_client, printer_factory, make_item, db_session
):
    """J (#671, queued first) short on X1C-1 and X1C-2; S pinned to X1C-1 (queued after) short there.

    Print anyway on S sends it to X1C-1 (noted as taken). The list still offers J
    without a printer and the route accepts it; the next pass looks at J first and
    may give it X1C-1, ahead of S.
    A second bound Print anyway on X1C-1 is refused for exactly this.
    """
    p1 = await printer_factory(name="X1C-1", model="X1C")
    p2 = await printer_factory(name="X1C-2", model="X1C")
    helper = _t3615.TestTodoAccess()
    _admin, member = await helper._setup(async_client, ["queue:read_all", "queue:update_all", "queue:start_unreviewed"])
    j = await _variant_job(db_session, make_item, helper.member_id)
    s = await make_item(p1.id, name="S", created_by_id=helper.member_id)
    scheduler._filament_holds = {
        j.id: [FilamentHold(j.id, p1.id, "X1C", (SHORT,)), FilamentHold(j.id, p2.id, "X1C", (SHORT,))],
        s.id: [FilamentHold(s.id, p1.id, None, (SHORT,))],
    }
    with _idle(p1.id, p2.id):
        sent = await async_client.post(
            f"/api/v1/queue/{s.id}/start",
            params={"skip_filament_check": "true", "printer_id": p1.id},
            headers=_auth(member),
        )
        assert sent.status_code == 200, sent.text
        assert p1.id in scheduler.taken_printers_snapshot()
        body = (await async_client.get(URL, headers=_auth(member))).json()
        offered = _unbound_offered(body, j.id)
        ok = await async_client.post(
            f"/api/v1/queue/{j.id}/start", params={"skip_filament_check": "true"}, headers=_auth(member)
        )
    assert ok.status_code == 200, ok.text
    # Expected: not offered while a printer it could take is sent a job queued after it.
    assert not offered, body
