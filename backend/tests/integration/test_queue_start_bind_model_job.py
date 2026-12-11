"""Start binding a model job: refusals, the asked mapping, Print anyway merge, rack nozzle mapping."""

from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.filament_deficit import FilamentDeficit
from backend.app.services.print_scheduler import scheduler

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def _model_job(db_session, archive_id, mapping):
    item = PrintQueueItem(
        printer_id=None,
        target_model="P1S",
        archive_id=archive_id,
        status="pending",
        position=1,
        ams_mapping=json.dumps(mapping) if mapping is not None else None,
    )
    db_session.add(item)
    await db_session.commit()
    await db_session.refresh(item)
    return item


async def test_refused_bind_start_leaves_row_untouched(async_client, db_session, printer_factory, archive_factory):
    a = await printer_factory(name="P1S A", model="P1S")
    b = await printer_factory(name="P1S B", model="P1S")
    archive = await archive_factory(a.id)
    item = await _model_job(db_session, archive.id, [2])

    short = [
        {
            "slot_id": 1,
            "ams_id": 0,
            "tray_id": 0,
            "filament_type": "PLA",
            "required_grams": 40.0,
            "remaining_grams": 5.0,
        }
    ]
    with (
        patch("backend.app.services.print_scheduler.printer_manager.is_connected", return_value=True),
        patch.object(scheduler, "missing_filament_for_start", AsyncMock(return_value=None)),
        patch.object(scheduler, "model_job_filament_deficit", AsyncMock(return_value=short)),
    ):
        r = await async_client.post(f"/api/v1/queue/{item.id}/start?printer_id={b.id}")
    assert r.status_code == 409, r.text
    await db_session.refresh(item)
    row = item
    assert row.printer_id is None
    assert json.loads(row.ams_mapping) == [2]
    assert not row.skip_filament_check


async def test_bind_question_is_asked_on_fresh_mapping_not_foreign(
    async_client, db_session, printer_factory, archive_factory
):
    """The pinned-style checks see no foreign mapping while the job is bound for the check."""
    a = await printer_factory(name="P1S A", model="P1S")
    b = await printer_factory(name="P1S B", model="P1S")
    archive = await archive_factory(a.id)
    item = await _model_job(db_session, archive.id, [2])

    seen: list = []

    async def _missing(_db, it):
        seen.append(it.ams_mapping)
        return None

    async def _deficit(_db, it, printer_id=None):
        seen.append(it.ams_mapping)
        return []

    with (
        patch("backend.app.services.print_scheduler.printer_manager.is_connected", return_value=True),
        patch.object(scheduler, "missing_filament_for_start", side_effect=_missing),
        patch.object(scheduler, "model_job_filament_deficit", side_effect=_deficit),
    ):
        r = await async_client.post(f"/api/v1/queue/{item.id}/start?printer_id={b.id}")
    assert r.status_code == 200, r.text
    assert seen == [None, None]
    await db_session.refresh(item)
    row = item
    assert row.printer_id == b.id and row.ams_mapping is None


@pytest.mark.parametrize(
    ("stored", "planned", "expected"),
    [
        ([0, -1], [1], [1, -1]),
        ([0, 1], [1], [1, -1]),  # never one tray twice
        ([0, 1, 2], [2], [2, 1, -1]),
        ([-1, 3], [-1], None),  # nothing new: keep stored
        ([0], [1, 2], [1, 2]),
    ],
)
async def test_print_anyway_merge(db_session, stored, planned, expected):
    item = PrintQueueItem(id=999, printer_id=1, status="pending", position=1, ams_mapping=json.dumps(stored))
    with patch.object(scheduler, "_planned_mapping", AsyncMock(return_value=planned)):
        got = await scheduler.mapping_for_print_anyway(db_session, item, 1)
    assert got == expected


async def test_bind_start_on_rack_printer_drops_nozzle_mapping_like_scheduler(
    async_client, db_session, printer_factory, archive_factory
):
    """MINOR finding: the scheduler's model branch drops a model job's nozzle_mapping on a
    nozzle-rack printer (print_scheduler.py ~5157); Start's bind keeps it, and dispatch
    sends a stored one verbatim instead of resolving the rack."""
    a = await printer_factory(name="H2C A", model="H2C")
    b = await printer_factory(name="H2C B", model="H2C")
    archive = await archive_factory(a.id)
    item = PrintQueueItem(
        printer_id=None,
        target_model="H2C",
        archive_id=archive.id,
        status="pending",
        position=1,
        nozzle_mapping=json.dumps([16, 17]),
    )
    db_session.add(item)
    await db_session.commit()
    with (
        patch("backend.app.services.print_scheduler.printer_manager.is_connected", return_value=True),
        patch.object(scheduler, "missing_filament_for_start", AsyncMock(return_value=None)),
        patch.object(scheduler, "model_job_filament_deficit", AsyncMock(return_value=[])),
    ):
        r = await async_client.post(f"/api/v1/queue/{item.id}/start?printer_id={b.id}")
    assert r.status_code == 200, r.text
    await db_session.refresh(item)
    assert item.nozzle_mapping is None, f"bound by Start, the job keeps rack positions {item.nozzle_mapping}"
