"""A short job's carried hold is read again when the printer's spools change (#3615).

A shortfall comes from the spools assigned to the slots and their weights, not
from the trays the printer reports: assigning a full spool, or correcting a
weight, leaves the slots as they were.
"""

from unittest.mock import AsyncMock, MagicMock

import pytest

from backend.app.models.spool import Spool
from backend.app.models.spool_assignment import SpoolAssignment
from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import FilamentHold, TodoFilament
from backend.tests.unit.test_scheduler_model_filament_short_3137 import queue_db  # noqa: F401 - fixture

SHORT_RED = TodoFilament("PLA", "#FF0000", "Red", short=True)


def _short_job(**fields):
    values = {
        "id": 41,
        "printer_id": 1,
        "target_model": None,
        "filament_short": True,
        "filament_overrides": None,
        "waiting_reason": "x",
    }
    return MagicMock(**{**values, **fields})


def _scheduler():
    scheduler = PrintScheduler()
    slots = [{"global_tray_id": 0, "type": "PLA", "color": "FF0000FF", "remain": -1}]
    scheduler._slot_hint_inputs = MagicMock(return_value=(MagicMock(), slots, set()))
    scheduler._filament_holds = {41: [FilamentHold(41, 1, None, (SHORT_RED,))]}
    return scheduler


@pytest.mark.asyncio
async def test_a_full_spool_assigned_to_the_slot_ends_the_short_hold(queue_db):  # noqa: F811
    scheduler = _scheduler()
    missing = {"v": [SHORT_RED]}
    scheduler._staged_hold_filaments = AsyncMock(side_effect=lambda *a, **k: list(missing["v"]))
    async with queue_db.session_maker() as db:
        item = _short_job()
        spool = Spool(material="PLA", label_weight=1000, weight_used=988)
        db.add(spool)
        await db.flush()
        db.add(SpoolAssignment(spool_id=spool.id, printer_id=1, ams_id=0, tray_id=0))
        await db.commit()
        assert await scheduler._recheck_carried_hold(db, item, "P") == [SHORT_RED]
        assert await scheduler._recheck_carried_hold(db, item, "P") is None  # nothing changed

        # The To do list's own action: a full spool for the slot. The slots read the same.
        scheduler._assignment_memo.clear()
        spool.weight_used = 0
        await db.commit()
        missing["v"] = []
        assert await scheduler._recheck_carried_hold(db, item, "P") == [], "the shortfall outlived the spool"


@pytest.mark.asyncio
async def test_the_assignments_are_read_once_per_printer_and_pass(queue_db):  # noqa: F811
    scheduler = PrintScheduler()
    async with queue_db.session_maker() as db:
        db.execute = AsyncMock(wraps=db.execute)
        first = await scheduler._assignment_signature(db, _short_job(id=1))
        again = await scheduler._assignment_signature(db, _short_job(id=2))
        assert first == again
        assert db.execute.await_count == 2  # one read of each table, for both jobs


@pytest.mark.asyncio
async def test_a_job_that_is_not_short_reads_no_assignments():
    scheduler = PrintScheduler()
    db = MagicMock()
    assert await scheduler._assignment_signature(db, _short_job(filament_short=False)) is None
    db.execute.assert_not_called()
