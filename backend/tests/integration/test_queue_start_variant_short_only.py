""" "Print anyway" for a short-only job with printer alternatives (#671).

The To do list offers the unbound button for it. The button sends the start
without skip_filament_check (the question comes from the 409). A job with
variants cannot be checked from the request, so it is asked about the short
spools the last pass held it on; the answer then sticks.
"""

from __future__ import annotations

import pytest

from backend.app.services.print_scheduler import scheduler
from backend.app.services.queue_todo import FilamentHold
from backend.tests.integration import test_queue_todo_3615 as _t3615
from backend.tests.integration.test_queue_todo_3615 import (  # noqa: F401 - fixtures
    URL,
    _auth,
    make_item,
)
from backend.tests.integration.test_queue_todo_actions_scoped import SHORT, _idle
from backend.tests.integration.test_queue_todo_print_anyway_endpoints import (  # noqa: F401
    _quiet,
    _unbound_offered,
    _variant_job,
)

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_print_anyway_on_a_variant_job_is_not_a_no_op(async_client, printer_factory, make_item, db_session):
    p1 = await printer_factory(name="X1C-1", model="X1C")
    helper = _t3615.TestTodoAccess()
    _admin, member = await helper._setup(async_client, ["queue:read_all", "queue:update_own", "queue:start_unreviewed"])
    j = await _variant_job(db_session, make_item, helper.member_id)
    j.waiting_reason = "Waiting for filament: X1C-1 (needs more filament)"
    await db_session.commit()
    scheduler._filament_holds = {j.id: [FilamentHold(j.id, p1.id, "X1C", (SHORT,))]}
    with _idle(p1.id):
        body = (await async_client.get(URL, headers=_auth(member))).json()
        assert _unbound_offered(body, j.id), body
        # What the To do button sends on its first press (useStartQueueItem: no skip).
        r = await async_client.post(f"/api/v1/queue/{j.id}/start", headers=_auth(member))
    await db_session.refresh(j)
    # The question is asked on the short spools the last pass held it on.
    assert r.status_code == 409, (r.status_code, r.text)
    assert r.json()["detail"]["code"] == "insufficient_filament"
    assert r.json()["detail"]["deficit"], r.text
    with _idle(p1.id):
        r = await async_client.post(f"/api/v1/queue/{j.id}/start?skip_filament_check=true", headers=_auth(member))
    assert r.status_code == 200, r.text
    await db_session.refresh(j)
    assert j.skip_filament_check
