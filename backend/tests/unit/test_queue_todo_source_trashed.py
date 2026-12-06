"""A job whose library file is in the trash is held, listed on its own and never dispatched."""

from datetime import datetime, timezone
from unittest.mock import MagicMock

import pytest
from sqlalchemy import select, update

from backend.app.models.library import LibraryFile
from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import _SOURCE_TRASHED_REASON, PrintScheduler
from backend.app.services.queue_todo import FilamentHold, TodoFilament, TodoJob, build_todo
from backend.tests.unit.test_scheduler_model_filament_short_3137 import (
    _add_item,
    _get_item,
    _run,
    queue_db,  # noqa: F401 - fixture
)


async def _trash(ctx, item_id):
    async with ctx.session_maker() as db:
        lib_id = (
            await db.execute(select(PrintQueueItem.library_file_id).where(PrintQueueItem.id == item_id))
        ).scalar_one()
        await db.execute(
            update(LibraryFile).where(LibraryFile.id == lib_id).values(deleted_at=datetime.now(timezone.utc))
        )
        await db.commit()


class TestSchedulerHold:
    @pytest.mark.asyncio
    async def test_a_trashed_job_is_held_and_not_dispatched(self, queue_db):  # noqa: F811
        item_id = await _add_item(queue_db)
        await _trash(queue_db, item_id)
        scheduler = PrintScheduler()
        launched = MagicMock()
        await _run(queue_db, scheduler, short=set(), launched=launched)
        await _run(queue_db, scheduler, short=set(), launched=launched)
        item = await _get_item(queue_db, item_id)
        assert item.status == "pending"
        assert item.waiting_reason == _SOURCE_TRASHED_REASON
        launched.assert_not_called()
        assert scheduler.filament_holds_snapshot() == {}
        assert scheduler.prepare_snapshot() == {}

    @pytest.mark.asyncio
    async def test_a_restored_file_releases_the_job(self, queue_db):  # noqa: F811
        item_id = await _add_item(queue_db)
        await _trash(queue_db, item_id)
        scheduler = PrintScheduler()
        await _run(queue_db, scheduler, short=set(), launched=MagicMock())
        async with queue_db.session_maker() as db:
            await db.execute(update(LibraryFile).values(deleted_at=None))
            await db.commit()
        await _run(queue_db, scheduler, short=set(), launched=MagicMock())
        assert (await _get_item(queue_db, item_id)).waiting_reason != _SOURCE_TRASHED_REASON


class TestTodoEntry:
    def _job(self, job_id, pinned=None, trashed=True):
        ids = frozenset({pinned if pinned is not None else 8})
        return TodoJob(
            job_id,
            f"J{job_id}",
            ids,
            pinned,
            None if pinned is not None else "x1c",
            None if pinned is not None else "X1C",
            False,
            source_trashed=trashed,
        )

    def test_a_pinned_trashed_job_gets_one_entry_in_its_printer_group(self):
        jobs = [self._job(1, pinned=8), self._job(2, pinned=8), self._job(3, pinned=8, trashed=False)]
        # A hold recorded before the trash makes no load entry; plate clear lists only the live job.
        holds = {1: [FilamentHold(1, 8, None, (TodoFilament("PLA", "#FF0000", "Red"),))]}
        todo = build_todo(jobs, {8: "H2D"}, holds, [8], {}, [])
        (group,) = todo["groups"]
        assert [e["kind"] for e in group["entries"]] == ["plate_clear", "source_trashed"]
        trashed = group["entries"][1]
        assert [j["id"] for j in trashed["jobs"]] == [1, 2]
        assert all(
            not j["can_start"] and not j["short_only"] and j["short_only_printer_ids"] == [] for j in trashed["jobs"]
        )
        assert [j["id"] for j in group["entries"][0]["jobs"]] == [3]
        assert todo["count"] == 2

    def test_a_model_job_is_listed_under_its_model(self):
        todo = build_todo([self._job(1)], {8: "X1C"}, {}, [], {}, [])
        (group,) = todo["groups"]
        assert (group["printer_id"], group["target_model"]) == (None, "X1C")
        assert group["entries"][0]["kind"] == "source_trashed"
        assert todo["count"] == 1


class TestStagedJob:
    """A staged job keeps its unmatched-filament reason and hold while its file is in the trash (#2799)."""

    @pytest.mark.asyncio
    async def test_the_trash_does_not_overwrite_the_staged_reason(self, queue_db):  # noqa: F811
        reason = "Needs Red PLA — load it, then start"
        item_id = await _add_item(queue_db, printer_id=1, target_model=None, manual_start=True, waiting_reason=reason)
        await _trash(queue_db, item_id)
        scheduler = PrintScheduler()
        scheduler._filament_holds = {item_id: [FilamentHold(item_id, 1, None, (TodoFilament("PLA", "#FF0000"),))]}
        await _run(queue_db, scheduler, short=set(), launched=MagicMock())
        item = await _get_item(queue_db, item_id)
        assert item.waiting_reason == reason
        assert item.manual_start is True
        assert scheduler.filament_holds_snapshot()[item_id]

        async with queue_db.session_maker() as db:
            await db.execute(update(LibraryFile).values(deleted_at=None))
            await db.commit()
        await _run(queue_db, scheduler, short=set(), launched=MagicMock())
        item = await _get_item(queue_db, item_id)
        assert item.waiting_reason == reason
        assert scheduler.filament_holds_snapshot()[item_id]

    @pytest.mark.asyncio
    async def test_a_trashed_staged_job_is_no_reason_for_a_printer_standing_idle(self, queue_db):  # noqa: F811
        reason = "Needs Red PLA — load it, then start"
        item_id = await _add_item(queue_db, printer_id=1, target_model=None, manual_start=True, waiting_reason=reason)
        scheduler = PrintScheduler()
        scheduler._filament_holds = {item_id: [FilamentHold(item_id, 1, None, (TodoFilament("PLA", "#FF0000"),))]}
        await _run(queue_db, scheduler, short=set(), launched=MagicMock())
        assert scheduler._pass_filament_blocks == {1: {item_id: [TodoFilament("PLA", "#FF0000")]}}

        await _trash(queue_db, item_id)
        await _run(queue_db, scheduler, short=set(), launched=MagicMock())
        assert scheduler.filament_holds_snapshot()[item_id]  # still in the list
        assert item_id not in scheduler._pass_filament_blocks.get(1, {})
