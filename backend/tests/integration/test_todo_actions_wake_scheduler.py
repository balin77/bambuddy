"""The inventory actions the "To do" list offers wake the scheduler (#3615).

The list reads what the scheduler recorded in its last pass, so a spool created,
assigned or taken out of a slot should not wait out the interval to show.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import AsyncClient

from backend.app.models.settings import Settings
from backend.app.models.spool import Spool

WAKE = "backend.app.services.print_scheduler.PrintScheduler.wake"
SPOOL = {"material": "PLA", "subtype": "Basic", "brand": "Bambu", "rgba": "FF0000FF", "label_weight": 1000}
SAMPLE_SPOOL = {
    "id": 10,
    "filament": {"id": 1, "name": "PLA", "material": "PLA", "color_hex": "FF0000", "weight": 1000},
    "remaining_weight": 800.0,
    "used_weight": 200.0,
    "location": None,
    "archived": False,
    "extra": {},
}


@pytest.mark.asyncio
@pytest.mark.integration
async def test_creating_a_spool_wakes_the_scheduler(async_client: AsyncClient):
    with patch(WAKE) as wake:
        assert (await async_client.post("/api/v1/inventory/spools", json=SPOOL)).status_code == 200
    wake.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.integration
async def test_creating_spools_in_bulk_wakes_the_scheduler(async_client: AsyncClient):
    with patch(WAKE) as wake:
        resp = await async_client.post("/api/v1/inventory/spools/bulk", json={"spool": SPOOL, "quantity": 2})
        assert resp.status_code == 200
    wake.assert_called_once()


@pytest.mark.asyncio
@pytest.mark.integration
async def test_assigning_and_unassigning_a_spool_wake_the_scheduler(
    async_client: AsyncClient, printer_factory, db_session
):
    printer = await printer_factory(name="P1")
    spool = Spool(material="PLA", brand="Bambu", rgba="FF0000FF", label_weight=1000, weight_used=0)
    db_session.add(spool)
    await db_session.commit()
    await db_session.refresh(spool)

    with patch("backend.app.services.printer_manager.printer_manager") as pm, patch(WAKE) as wake:
        pm.get_client.return_value = MagicMock()
        pm.get_status.return_value = None
        resp = await async_client.post(
            "/api/v1/inventory/assignments",
            json={"spool_id": spool.id, "printer_id": printer.id, "ams_id": 0, "tray_id": 0},
        )
        assert resp.status_code == 200
        assert wake.call_count == 1

        resp = await async_client.delete(f"/api/v1/inventory/assignments/{printer.id}/0/0")
        assert resp.status_code == 200
        assert wake.call_count == 2


@pytest.mark.asyncio
@pytest.mark.integration
async def test_spoolman_assign_and_unassign_wake_the_scheduler(async_client: AsyncClient, printer_factory, db_session):
    db_session.add(Settings(key="spoolman_enabled", value="true"))
    db_session.add(Settings(key="spoolman_url", value="http://localhost:7912"))
    await db_session.commit()
    printer = await printer_factory(name="P1")
    client = MagicMock()
    client.base_url = "http://localhost:7912"
    client.health_check = AsyncMock(return_value=True)
    client.get_spool = AsyncMock(return_value=SAMPLE_SPOOL)
    client.get_spools = AsyncMock(return_value=[])
    client.merge_spool_extra = AsyncMock(return_value={"id": 0, "extra": {}})

    with (
        patch("backend.app.api.routes.spoolman_inventory._get_client", AsyncMock(return_value=client)),
        patch(WAKE) as wake,
    ):
        resp = await async_client.post(
            "/api/v1/spoolman/inventory/slot-assignments",
            json={"spoolman_spool_id": 10, "printer_id": printer.id, "ams_id": 0, "tray_id": 0},
        )
        assert resp.status_code == 200
        assert wake.call_count == 1

        resp = await async_client.delete("/api/v1/spoolman/inventory/slot-assignments/10")
        assert resp.status_code == 200
        assert wake.call_count == 2
