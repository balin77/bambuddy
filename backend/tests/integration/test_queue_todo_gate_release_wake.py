"""The "Plate is clear" and "Refill" actions wake the scheduler.

Both release a gate the queue waits on, and the To do entry vanishes at once
(it is read live). Without a wake the next job only starts at the scheduler's
next regular pass, up to 30 s later, while the list says nothing is needed.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import scheduler

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_plate_clear_wakes_the_scheduler(async_client, printer_factory):
    printer = await printer_factory(name="P1S")
    with (
        patch("backend.app.api.routes.printers.printer_manager.get_status", return_value=MagicMock(state="FINISH")),
        patch("backend.app.api.routes.printers.printer_manager.is_awaiting_plate_clear", return_value=True),
        patch("backend.app.api.routes.printers.printer_manager.set_awaiting_plate_clear"),
        patch.object(scheduler, "wake") as wake,
    ):
        response = await async_client.post(f"/api/v1/printers/{printer.id}/clear-plate")
    assert response.status_code == 200, response.text
    assert wake.called


async def test_refill_wakes_the_scheduler(async_client, printer_factory):
    printer = await printer_factory(plate_capacity=5, plates_remaining=0)
    with (
        patch("backend.app.api.routes.printers.ws_manager.send_printer_plates_changed", AsyncMock()),
        patch.object(scheduler, "wake") as wake,
    ):
        response = await async_client.post(f"/api/v1/printers/{printer.id}/refill-plates")
    assert response.status_code == 200, response.text
    assert wake.called
