"""Start / Print anyway does not bind a model job with "only if the previous
print succeeded" to a printer whose last queue print failed.

Bound there, the job would be a pinned job on that printer, and the next pass
would skip it as "Previous print failed or was aborted".
"""

from __future__ import annotations

from contextlib import ExitStack
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from backend.app.services.print_scheduler import PrintScheduler, scheduler
from backend.app.services.queue_todo import FilamentHold
from backend.tests.integration.test_queue_todo_3615 import (  # noqa: F401 - fixtures
    URL,
    _only_entries,
    make_item,
)
from backend.tests.integration.test_queue_todo_actions_scoped import SHORT, _idle

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


@pytest.fixture(autouse=True)
def _quiet():
    saved = {
        "_filament_holds": scheduler._filament_holds,
        "_sent_anyway": scheduler._sent_anyway,
        "_reserved_for": scheduler._reserved_for,
        "_taken_printers": scheduler._taken_printers,
    }
    scheduler._filament_holds = {}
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
    for k, v in saved.items():
        setattr(scheduler, k, v)


async def _setup(db_session, printer_factory, make_item):
    a = await printer_factory(name="X1C-A", model="X1C")
    b = await printer_factory(name="X1C-B", model="X1C")
    # A's last queue print failed (not acknowledged).
    await make_item(
        a.id,
        name="Failed",
        status="failed",
        completed_at=datetime.now(timezone.utc),
    )
    j = await make_item(None, name="J", target_model="X1C", require_previous_success=True)
    return a, b, j


async def _pass(test_engine, sched=None):
    maker = async_sessionmaker(test_engine, class_=AsyncSession, expire_on_commit=False)
    sched = sched or PrintScheduler()
    launched = MagicMock()
    skipped = AsyncMock()
    patches = [
        patch("backend.app.services.print_scheduler.async_session", maker),
        patch("backend.app.core.database.async_session", maker),
        patch("backend.app.services.print_scheduler.printer_manager.is_connected", MagicMock(return_value=True)),
        patch(
            "backend.app.services.print_scheduler.printer_manager.get_status",
            MagicMock(return_value=MagicMock(state="FINISH")),
        ),
        patch(
            "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
            MagicMock(return_value=False),
        ),
        patch("backend.app.services.print_scheduler.ha_sensor_manager.blocked_printers", AsyncMock(return_value={})),
        patch("backend.app.services.notification_service.notification_service.on_queue_job_waiting", AsyncMock()),
        patch("backend.app.services.notification_service.notification_service.on_queue_job_assigned", AsyncMock()),
        patch("backend.app.services.notification_service.notification_service.on_queue_job_skipped", skipped),
        patch.object(sched, "_check_auto_drying", AsyncMock()),
        patch.object(sched, "_ensure_ams_mapping", AsyncMock(return_value=None)),
        patch.object(sched, "_block_on_filament_deficit", AsyncMock(return_value=False)),
        patch.object(sched, "_get_smart_plugs", AsyncMock(return_value=[])),
        patch.object(sched, "_launch_uploads", launched),
    ]
    with ExitStack() as stack:
        for p in patches:
            stack.enter_context(p)
        await sched.check_queue()
    return launched, skipped


async def test_start_refuses_binding_to_a_printer_whose_last_print_failed(
    async_client, printer_factory, make_item, db_session
):
    a, _b, j = await _setup(db_session, printer_factory, make_item)
    with (
        _idle(a.id),
        patch.object(scheduler, "missing_filament_for_start", AsyncMock(return_value=None)),
        patch.object(scheduler, "model_job_filament_deficit", AsyncMock(return_value=[])),
    ):
        r = await async_client.post(
            f"/api/v1/queue/{j.id}/start", params={"skip_filament_check": "true", "printer_id": a.id}
        )
    await db_session.refresh(j)
    assert r.status_code == 409, (r.status_code, r.text, j.printer_id)
    assert j.printer_id is None
