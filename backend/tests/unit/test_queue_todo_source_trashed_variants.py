"""A cross-model job (#671) is not held for the trash because of one alternative.

The scheduler writes the alternative it picked onto the row; when that file
is trashed later, another alternative can still print.
"""

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from backend.app.models.library import LibraryFile
from backend.app.models.print_queue import PrintQueueItem, PrintQueueVariant
from backend.app.services.print_scheduler import _SOURCE_TRASHED_REASON, PrintScheduler
from backend.app.services.queue_todo import item_source_trashed
from backend.tests.unit.test_scheduler_model_filament_short_3137 import (
    _get_item,
    _run,
    queue_db,  # noqa: F401
)


@pytest.mark.asyncio
async def test_a_cross_model_job_is_not_held_for_one_trashed_alternative(queue_db):  # noqa: F811
    async with queue_db.session_maker() as db:
        libs = []
        for n in (1, 2):
            lib = LibraryFile(
                filename=f"v{n}.gcode.3mf",
                file_path=f"/library/v{n}.gcode.3mf",
                file_size=10,
                file_type="gcode.3mf",
                file_metadata={"sliced_for_model": "X1C"},
            )
            db.add(lib)
            libs.append(lib)
        await db.flush()
        item = PrintQueueItem(status="pending", position=1, target_model="X1C")
        item.variants.extend(
            [
                PrintQueueVariant(library_file_id=libs[0].id, target_model="X1C", position=0),
                PrintQueueVariant(library_file_id=libs[1].id, target_model="X1C", position=1),
            ]
        )
        db.add(item)
        await db.commit()
        item_id, lib1 = item.id, libs[0].id

    scheduler = PrintScheduler()
    # Pass 1: no printer idle, the job is resolved to its first alternative and held.
    await _run(queue_db, scheduler, short={1, 2, 3}, launched=MagicMock())
    row = await _get_item(queue_db, item_id)

    # The first alternative's file goes to the trash; the second one is fine.
    async with queue_db.session_maker() as db:
        await db.execute(
            update(LibraryFile).where(LibraryFile.id == lib1).values(deleted_at=datetime.now(timezone.utc))
        )
        await db.commit()

    launched = MagicMock()
    await _run(queue_db, scheduler, short=set(), launched=launched)
    async with queue_db.session_maker() as db:
        loaded = (
            await db.execute(
                select(PrintQueueItem)
                .options(selectinload(PrintQueueItem.library_file), selectinload(PrintQueueItem.variants))
                .where(PrintQueueItem.id == item_id)
            )
        ).scalar_one()
        # The To do list offers Start, not "in the trash".
        assert loaded.variants
        assert not item_source_trashed(loaded)
    # The user presses Print anyway / Start: manual_start is cleared.
    async with queue_db.session_maker() as db:
        await db.execute(
            update(PrintQueueItem).where(PrintQueueItem.id == item_id).values(manual_start=False, filament_short=False)
        )
        await db.commit()
    launched = MagicMock()
    await _run(queue_db, scheduler, short=set(), launched=launched)
    row = await _get_item(queue_db, item_id)
    assert row.waiting_reason != _SOURCE_TRASHED_REASON


def test_a_variant_job_is_trashed_only_when_every_variant_file_is():
    from types import SimpleNamespace

    trashed = SimpleNamespace(deleted_at="2026-12-01")
    kept = SimpleNamespace(deleted_at=None)

    def job(*files):
        return SimpleNamespace(
            archive_id=None, library_file=None, variants=[SimpleNamespace(library_file=f) for f in files]
        )

    assert item_source_trashed(job(trashed, trashed))
    assert not item_source_trashed(job(trashed, kept))
    # A variant whose file is gone for good (or not loaded) is no file in the trash.
    assert not item_source_trashed(job(trashed, None))
