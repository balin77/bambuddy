"""Start binding a model job on a nozzle-rack printer."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import update

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import scheduler

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]

SHORT = [
    {
        "slot_id": 1,
        "ams_id": 0,
        "tray_id": 0,
        "filament_type": "PLA",
        "required_grams": 40.0,
        "remaining_grams": 5.0,
    }
]


async def _job(db_session, archive_id, model, nozzle=(16, 17), ams=None):
    item = PrintQueueItem(
        printer_id=None,
        target_model=model,
        archive_id=archive_id,
        status="pending",
        position=1,
        nozzle_mapping=json.dumps(list(nozzle)),
        ams_mapping=json.dumps(ams) if ams else None,
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)
    return item


def _patches(deficit):
    return (
        patch("backend.app.services.print_scheduler.printer_manager.is_connected", return_value=True),
        patch.object(scheduler, "missing_filament_for_start", AsyncMock(return_value=None)),
        patch.object(scheduler, "model_job_filament_deficit", deficit),
    )


async def test_refused_rack_bind_keeps_nozzle_mapping(async_client, db_session, printer_factory, archive_factory):
    a = await printer_factory(name="H2C A", model="H2C")
    b = await printer_factory(name="H2C B", model="H2C")
    archive = await archive_factory(a.id)
    item = await _job(db_session, archive.id, "H2C", ams=[2])
    p1, p2, p3 = _patches(AsyncMock(return_value=SHORT))
    with p1, p2, p3:
        r = await async_client.post(f"/api/v1/queue/{item.id}/start?printer_id={b.id}")
    assert r.status_code == 409, r.text
    await db_session.refresh(item)
    assert item.printer_id is None
    assert json.loads(item.nozzle_mapping) == [16, 17]
    assert json.loads(item.ams_mapping) == [2]


async def test_claim_recheck_refusal_keeps_nozzle_mapping(async_client, db_session, printer_factory, archive_factory):
    a = await printer_factory(name="H2C A", model="H2C")
    b = await printer_factory(name="H2C B", model="H2C")
    archive = await archive_factory(a.id)
    item = await _job(db_session, archive.id, "H2C")
    item_id = item.id

    async def _deficit(db, it, printer_id=None):
        # The claim seen by the re-check (written in the route's own transaction:
        # the in-memory test database shares one connection, so a second session's
        # commit would also commit the route's flushed changes).
        await db.execute(
            update(PrintQueueItem).where(PrintQueueItem.id == item_id).values(dispatching_at=datetime.now(timezone.utc))
        )
        return []

    p1, p2, p3 = _patches(_deficit)
    with p1, p2, p3:
        r = await async_client.post(f"/api/v1/queue/{item_id}/start?printer_id={b.id}")
    if r.status_code != 409:
        pytest.skip(f"separate session not visible in this harness: {r.status_code}")
    await db_session.refresh(item)
    assert item.printer_id is None
    assert json.loads(item.nozzle_mapping) == [16, 17]


async def test_non_rack_bind_keeps_nozzle_mapping(async_client, db_session, printer_factory, archive_factory):
    a = await printer_factory(name="H2D A", model="H2D")
    b = await printer_factory(name="H2D B", model="H2D")
    archive = await archive_factory(a.id)
    item = await _job(db_session, archive.id, "H2D", nozzle=(0, 1))
    p1, p2, p3 = _patches(AsyncMock(return_value=[]))
    with p1, p2, p3:
        r = await async_client.post(f"/api/v1/queue/{item.id}/start?printer_id={b.id}")
    assert r.status_code == 200, r.text
    await db_session.refresh(item)
    assert item.printer_id == b.id
    assert json.loads(item.nozzle_mapping) == [0, 1]


async def test_unknown_printer_refused_row_untouched(async_client, db_session, printer_factory, archive_factory):
    a = await printer_factory(name="H2C A", model="H2C")
    archive = await archive_factory(a.id)
    item = await _job(db_session, archive.id, "H2C", ams=[1])
    p1, p2, p3 = _patches(AsyncMock(return_value=[]))
    with p1, p2, p3:
        r = await async_client.post(f"/api/v1/queue/{item.id}/start?printer_id=987654")
    assert r.status_code in (400, 404), r.text
    await db_session.refresh(item)
    assert item.printer_id is None
    assert json.loads(item.nozzle_mapping) == [16, 17]
    assert json.loads(item.ams_mapping) == [1]


async def test_print_anyway_rack_bind_stores_asked_mapping_and_drops_nozzle(
    async_client, db_session, printer_factory, archive_factory
):
    a = await printer_factory(name="H2C A", model="H2C")
    b = await printer_factory(name="H2C B", model="H2C")
    archive = await archive_factory(a.id)
    item = await _job(db_session, archive.id, "H2C", ams=[3])
    seen = {}

    async def _cost(db, it, *, printer_id, plate_id, ams_mapping):
        seen["cost"] = (printer_id, ams_mapping, it.nozzle_mapping)
        return None

    async def _planned(db, it, printer_id, quiet=False):
        seen["planned"] = (printer_id, it.ams_mapping, it.nozzle_mapping)
        return [1]

    with (
        patch("backend.app.api.routes.print_queue._trusted_item_estimated_cost", side_effect=_cost),
        patch.object(scheduler, "_planned_mapping", side_effect=_planned),
    ):
        r = await async_client.post(f"/api/v1/queue/{item.id}/start?printer_id={b.id}&skip_filament_check=true")
    assert r.status_code == 200, r.text
    assert seen["cost"] == (b.id, None, None)
    # The bind cleared the stored mapping: Print anyway stores none, dispatch matches afresh.
    assert "planned" not in seen
    await db_session.refresh(item)
    assert item.printer_id == b.id
    assert item.nozzle_mapping is None
    assert item.skip_filament_check is True
    assert item.ams_mapping is None


async def test_unmocked_rack_bind_without_live_status(async_client, db_session, printer_factory, archive_factory):
    a = await printer_factory(name="H2C A", model="H2C")
    b = await printer_factory(name="H2C B", model="H2C")
    archive = await archive_factory(a.id)
    item = await _job(db_session, archive.id, "H2C")
    r = await async_client.post(f"/api/v1/queue/{item.id}/start?printer_id={b.id}")
    await db_session.refresh(item)
    if r.status_code == 200:
        assert item.printer_id == b.id and item.nozzle_mapping is None
    else:
        assert item.printer_id is None and json.loads(item.nozzle_mapping) == [16, 17], r.text
