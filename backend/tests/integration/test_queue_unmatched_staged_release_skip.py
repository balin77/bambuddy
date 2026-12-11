"""A bound model job staged on A for a filament A does not have
(unmatched hold, #2799), answered with Print anyway from Start without a
printer, loses the skip when A's failure sends it back to its model."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from backend.app.services.print_scheduler import scheduler
from backend.tests.integration.test_queue_start_bind_failed_printer import _pass, _quiet  # noqa: F401
from backend.tests.integration.test_queue_todo_3615 import URL, _only_entries, make_item  # noqa: F401
from backend.tests.integration.test_queue_todo_actions_scoped import _idle

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_unmatched_staged_print_anyway_drops_skip_after_release(
    async_client, printer_factory, make_item, db_session, test_engine
):
    a = await printer_factory(name="X1C-A", model="X1C")
    b = await printer_factory(name="X1C-B", model="X1C")
    await make_item(a.id, name="Failed", status="failed", completed_at=datetime.now(timezone.utc))
    j = await make_item(
        a.id,
        name="J",
        target_model="X1C",
        require_previous_success=True,
        manual_start=True,
        filament_short=False,
    )
    j.waiting_reason = "X1C-A needs PLA Lava Red"
    await db_session.commit()
    with _idle(a.id, b.id):
        r = await async_client.post(f"/api/v1/queue/{j.id}/start", params={"skip_filament_check": "true"})
    assert r.status_code == 200, r.text
    await _pass(test_engine, sched=scheduler)
    await db_session.refresh(j)
    assert j.printer_id is None
    assert j.skip_filament_check is False, "Print anyway given for A's missing filament travels to B"
