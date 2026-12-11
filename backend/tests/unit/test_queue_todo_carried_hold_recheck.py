"""A staged job's carried hold is read again when its printer's trays change (#3615)."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import FilamentHold, TodoFilament
from backend.tests.unit.test_scheduler_model_filament_short_3137 import (
    _add_item,
    _run,
    queue_db,  # noqa: F401 - fixture
)

RED = TodoFilament("PLA", "#FF0000", "Red")
BLUE = TodoFilament("PETG", "#0000FF", "Blue")


def _staged(printer_id=8):
    return MagicMock(
        id=41,
        printer_id=printer_id,
        target_model=None,
        filament_short=True,
        filament_overrides=None,
        waiting_reason="x",
    )


def _scheduler(slots):
    scheduler = PrintScheduler()
    scheduler._pass_holds = {}
    scheduler._filament_holds = {41: [FilamentHold(41, 8, None, (RED, BLUE))]}
    scheduler._slot_hint_inputs = MagicMock(return_value=(MagicMock(), slots, set()))
    return scheduler


class TestCarryWithCurrent:
    def test_what_is_still_missing_replaces_the_carried_filaments(self):
        scheduler = _scheduler([])
        assert scheduler._carry_filament_hold(_staged(), [BLUE])
        (hold,) = scheduler._pass_holds[41]
        assert hold.filaments == (BLUE,)

    def test_nothing_missing_carries_nothing(self):
        scheduler = _scheduler([])
        assert scheduler._carry_filament_hold(_staged(), [])
        assert scheduler._pass_holds == {}

    def test_without_a_reading_the_earlier_hold_is_carried_as_before(self):
        scheduler = _scheduler([])
        assert scheduler._carry_filament_hold(_staged())
        assert scheduler._pass_holds[41][0].filaments == (RED, BLUE)


class TestRecheck:
    @pytest.mark.asyncio
    async def test_a_filament_that_is_loaded_now_is_dropped(self):
        scheduler = _scheduler([{"global_tray_id": 0, "type": "PLA"}])
        scheduler._staged_hold_filaments = AsyncMock(return_value=[BLUE])
        assert await scheduler._recheck_carried_hold(AsyncMock(), _staged(), "P") == [BLUE]

    @pytest.mark.asyncio
    async def test_it_is_read_again_only_when_the_slots_change(self):
        scheduler = _scheduler([{"global_tray_id": 0, "type": "PLA"}])
        scheduler._staged_hold_filaments = AsyncMock(return_value=[BLUE])
        item = _staged()
        await scheduler._recheck_carried_hold(AsyncMock(), item, "P")
        assert await scheduler._recheck_carried_hold(AsyncMock(), item, "P") is None
        assert scheduler._staged_hold_filaments.await_count == 1

        scheduler._slot_hint_inputs = MagicMock(
            return_value=(MagicMock(), [{"global_tray_id": 0, "type": "ABS"}], set())
        )
        await scheduler._recheck_carried_hold(AsyncMock(), item, "P")
        assert scheduler._staged_hold_filaments.await_count == 2

    @pytest.mark.asyncio
    async def test_a_printer_without_trays_keeps_its_hold(self):
        scheduler = _scheduler([])
        scheduler._slot_hint_inputs = MagicMock(return_value=None)
        scheduler._staged_hold_filaments = AsyncMock(return_value=[])
        assert await scheduler._recheck_carried_hold(AsyncMock(), _staged(), "P") is None
        scheduler._staged_hold_filaments.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_a_reading_that_fails_keeps_the_hold(self):
        scheduler = _scheduler([{"global_tray_id": 0}])
        scheduler._staged_hold_filaments = AsyncMock(side_effect=RuntimeError("boom"))
        assert await scheduler._recheck_carried_hold(AsyncMock(), _staged(), "P") is None

    @pytest.mark.asyncio
    async def test_a_job_without_a_printer_is_not_read(self):
        scheduler = _scheduler([{"global_tray_id": 0}])
        scheduler._staged_hold_filaments = AsyncMock(return_value=[])
        assert await scheduler._recheck_carried_hold(AsyncMock(), _staged(printer_id=None), "P") is None


class TestInThePass:
    @pytest.mark.asyncio
    async def test_a_staged_job_whose_filament_was_loaded_leaves_the_list(self, queue_db):  # noqa: F811
        item_id = await _add_item(queue_db, target_model=None, printer_id=1, manual_start=True, filament_short=True)
        scheduler = PrintScheduler()
        scheduler._filament_holds = {item_id: [FilamentHold(item_id, 1, None, (RED,))]}
        scheduler._slot_hint_inputs = MagicMock(
            return_value=(MagicMock(), [{"global_tray_id": 0, "type": "PLA"}], set())
        )
        scheduler._staged_hold_filaments = AsyncMock(return_value=[])
        with patch.object(scheduler, "_rebuild_filament_hold", AsyncMock()):
            await _run(queue_db, scheduler, short=set(), launched=MagicMock())
        assert item_id not in scheduler.filament_holds_snapshot()
        scheduler._staged_hold_filaments.assert_awaited_once()


class TestStagedHoldReadsLikeTheWriter:
    """``_staged_hold_filaments`` maps the way ``_unmatched_filament`` does (#3615)."""

    @staticmethod
    def _scheduler(unmatched):
        scheduler = PrintScheduler()
        scheduler._build_loaded_filaments = MagicMock(return_value=[{"x": 1}])
        scheduler._compute_ams_mapping_for_printer = AsyncMock(return_value=[-1])
        scheduler._unmatched_requirements = AsyncMock(return_value=unmatched)
        scheduler._no_stock_left = AsyncMock(return_value=False)
        return scheduler

    @staticmethod
    def _item(ams_mapping):
        from backend.app.services.print_scheduler import _UNMATCHED_HOLD_PREFIX

        return MagicMock(
            id=41,
            printer_id=8,
            target_model=None,
            filament_short=False,
            filament_overrides=None,
            ams_mapping=ams_mapping,
            waiting_reason=f"{_UNMATCHED_HOLD_PREFIX} PLA",
        )

    @pytest.mark.asyncio
    async def test_the_stored_mapping_of_a_pinned_job_is_the_one_read(self):
        scheduler = self._scheduler([{"type": "PLA", "color": "#FF0000", "color_name": "Red"}])
        # Dispatch keeps it as it is (nothing to fill, nothing that no longer fits).
        scheduler._planned_mapping = AsyncMock(return_value=[-1, 3])
        with patch("backend.app.services.print_scheduler.printer_manager.get_status", return_value=MagicMock()):
            filaments = await scheduler._staged_hold_filaments(AsyncMock(), self._item("[-1, 3]"), "P")
        assert [f.color_name for f in filaments] == ["Red"]
        scheduler._compute_ams_mapping_for_printer.assert_not_awaited()
        assert scheduler._unmatched_requirements.await_args.args[3] == [-1, 3]

    @pytest.mark.asyncio
    async def test_without_a_stored_mapping_it_is_computed_quietly(self):
        scheduler = self._scheduler([])
        with patch("backend.app.services.print_scheduler.printer_manager.get_status", return_value=MagicMock()):
            await scheduler._staged_hold_filaments(AsyncMock(), self._item(None), "P")
        assert scheduler._compute_ams_mapping_for_printer.await_args.kwargs == {"quiet": True}
        assert scheduler._unmatched_requirements.await_args.args[3] == [-1]

    @pytest.mark.asyncio
    async def test_a_forced_colour_out_of_stock_keeps_its_mark(self):
        scheduler = self._scheduler(
            [{"type": "PLA", "color": "#FF0000", "color_name": "Red", "force_color_match": True}]
        )
        scheduler._no_stock_left = AsyncMock(return_value=True)
        with patch("backend.app.services.print_scheduler.printer_manager.get_status", return_value=MagicMock()):
            filaments = await scheduler._staged_hold_filaments(AsyncMock(), self._item("[-1]"), "P")
        assert [f.no_stock for f in filaments] == [True]
