"""A job behind a running print finds only what that print leaves on the spool.

Seen on the farm: the To do list said the external spool had 333 g for a job of
613 g, while the print running from that spool still took 290 g of them. The
inventory books a print when it ends, so only 43 g were really left.
"""

from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import pytest

from backend.app.models.spool_assignment import SpoolAssignment
from backend.app.services import usage_tracker
from backend.app.services.filament_deficit import (
    compute_deficit_for_queue_item,
    describe_deficit,
    running_print_use,
)
from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import TodoFilament, _filament_dicts
from backend.tests.unit.services.test_filament_deficit import (
    _assign,
    _queue_item,
    _setup_archive_3mf,
    _spool,
)

EXTERNAL = (255, 0)


@pytest.fixture(autouse=True)
def _sessions():
    with (
        patch.dict(usage_tracker._active_sessions, clear=True),
        patch("backend.app.services.filament_deficit.app_settings.base_dir", Path("/")),
    ):
        yield


async def _job(db, tmp_path, printer_id, grams, mapping=(254,), status="pending"):
    folder = tmp_path / f"{status}-{grams}"
    folder.mkdir()
    archive = await _setup_archive_3mf(
        db, folder, [{"id": "1", "type": "PLA", "color": "#777E71", "used_g": str(grams)}]
    )
    item = await _queue_item(db, printer_id=printer_id, archive=archive, ams_mapping=list(mapping))
    item.status = status
    item.manual_start = False
    await db.commit()
    return item


def _session(printer_id, assignments):
    usage_tracker._active_sessions[printer_id] = usage_tracker.PrintSession(
        printer_id=printer_id,
        print_name="running",
        started_at=datetime.now(timezone.utc),
        spool_assignments=assignments,
    )


async def _farm(db, printer_factory, tmp_path, *, needs=613.0):
    printer = await printer_factory()
    spool = await _spool(db, label_weight=1000, weight_used=667.0)
    await _assign(db, printer_id=printer.id, spool_id=spool.id, ams_id=255, tray_id=0)
    await _job(db, tmp_path, printer.id, 290.0, status="printing")
    waiting = await _job(db, tmp_path, printer.id, needs)
    _session(printer.id, {EXTERNAL: spool.id})
    return printer, spool, waiting


@pytest.mark.asyncio
async def test_the_farm_case_counts_what_the_print_leaves(db_session, printer_factory, tmp_path):
    printer, _spool_row, waiting = await _farm(db_session, printer_factory, tmp_path)

    (row,) = await PrintScheduler()._short_while_busy(db_session, waiting)

    assert (row.remaining_grams, row.required_grams) == (43.0, 613.0)
    assert row.printing == ((255, 0, 290.0),)
    facts = describe_deficit([row])
    (listed,) = _filament_dicts([TodoFilament("PLA", "", short=True, short_trays=facts.trays)], trays=True)
    assert listed["short_trays"] == [{"ams_id": 255, "tray_id": 0, "remaining_grams": 43.0, "printing_grams": 290.0}]


@pytest.mark.asyncio
async def test_a_job_the_recorded_amount_would_cover_is_short_too(db_session, printer_factory, tmp_path):
    _printer, _spool_row, waiting = await _farm(db_session, printer_factory, tmp_path, needs=95.0)

    (row,) = await PrintScheduler()._short_while_busy(db_session, waiting)

    assert row.remaining_grams == 43.0


@pytest.mark.asyncio
async def test_without_a_stored_mapping_it_counts_the_same(db_session, printer_factory, tmp_path):
    printer, _spool_row, waiting = await _farm(db_session, printer_factory, tmp_path, needs=95.0)
    scheduler = PrintScheduler()

    async def mapping(*_a, **_k):
        return [254]

    with patch.object(scheduler, "_compute_ams_mapping_for_printer", mapping):
        assert await scheduler._filament_short_on(db_session, waiting, printer.id) is True


@pytest.mark.asyncio
async def test_a_job_the_rest_covers_is_not_short(db_session, printer_factory, tmp_path):
    _printer, _spool_row, waiting = await _farm(db_session, printer_factory, tmp_path, needs=40.0)

    assert await PrintScheduler()._short_while_busy(db_session, waiting) == []


@pytest.mark.asyncio
async def test_a_booked_print_is_not_taken_off_twice(db_session, printer_factory, tmp_path):
    printer, _spool_row, _waiting = await _farm(db_session, printer_factory, tmp_path)
    usage_tracker._active_sessions.clear()

    assert await running_print_use(db_session, printer.id) == {}


@pytest.mark.asyncio
async def test_a_spool_changed_during_the_print_keeps_its_amount(db_session, printer_factory, tmp_path):
    printer, _old, _waiting = await _farm(db_session, printer_factory, tmp_path)
    fresh = await _spool(db_session, label_weight=1000, weight_used=0.0)
    row = (await db_session.execute(SpoolAssignment.__table__.select())).first()
    assignment = await db_session.get(SpoolAssignment, row.id)
    assignment.spool_id = fresh.id
    await db_session.commit()

    assert await running_print_use(db_session, printer.id) == {}


@pytest.mark.asyncio
async def test_a_print_not_from_the_queue_takes_nothing(db_session, printer_factory, tmp_path):
    printer = await printer_factory()
    _session(printer.id, {EXTERNAL: 1})

    assert await running_print_use(db_session, printer.id) == {}


@pytest.mark.asyncio
async def test_the_scheduler_goes_on_when_the_print_cannot_be_read(db_session, printer_factory, tmp_path):
    _printer, _spool_row, waiting = await _farm(db_session, printer_factory, tmp_path)

    with patch("backend.app.services.print_scheduler.running_print_use", side_effect=OSError("broken file")):
        (row,) = await PrintScheduler()._short_while_busy(db_session, waiting)

    assert row.remaining_grams == 333.0


@pytest.mark.asyncio
async def test_with_filament_backup_the_pool_loses_what_the_print_takes(db_session, printer_factory, tmp_path):
    printer = await printer_factory()
    for tray in (0, 1):
        spool = await _spool(db_session, label_weight=1000, weight_used=900.0, slicer_filament="GFL99")
        await _assign(db_session, printer_id=printer.id, spool_id=spool.id, ams_id=0, tray_id=tray)
    item = await _job(db_session, tmp_path, printer.id, 150.0, mapping=(0,))

    async def backup(_printer_id):
        return True, {}, False

    with patch("backend.app.services.filament_deficit._get_printer_backup_context", backup):
        assert await compute_deficit_for_queue_item(db_session, item) == []
        (row,) = await compute_deficit_for_queue_item(db_session, item, printing={(0, 1): 80.0})

    assert row.pooled == ((0, 0, 100.0), (0, 1, 20.0))
    assert row.printing == ((0, 1, 80.0),)
