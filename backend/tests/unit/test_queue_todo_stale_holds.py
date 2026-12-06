"""Holds the scheduler noted for a job stop applying once the job changes."""

from unittest.mock import patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import FilamentHold, PrepareEntry, TodoFilament, TodoJob, build_todo

RED = TodoFilament("PLA", "#FF0000", "Red")


class TestHoldOnAnotherPrinter:
    def test_a_pinned_job_ignores_a_hold_recorded_on_its_old_printer(self):
        jobs = [TodoJob(1, "J1", frozenset({9}), 9, None, None, False)]
        holds = {1: [FilamentHold(1, 8, None, (RED,))]}

        todo = build_todo(jobs, {8: "A", 9: "B"}, holds, [], {}, [])

        assert todo == {"count": 0, "groups": []}

    def test_a_pinned_job_keeps_a_hold_on_its_own_printer(self):
        jobs = [TodoJob(1, "J1", frozenset({9}), 9, None, None, False)]
        holds = {1: [FilamentHold(1, 9, None, (RED,))]}

        todo = build_todo(jobs, {8: "A", 9: "B"}, holds, [], {}, [])

        assert todo["count"] == 1
        assert todo["groups"][0]["printer_id"] == 9


class TestForgetJob:
    def test_it_drops_holds_priorities_prepare_lines_and_memos_of_the_job(self):
        scheduler = PrintScheduler()
        scheduler._filament_holds = {1: [FilamentHold(1, 8, None, (RED,))], 2: [FilamentHold(2, 8, None, (RED,))]}
        scheduler._filament_priorities = {1: ("has_priority", None), 2: ("has_priority", None)}
        scheduler._prepare = {
            9: (PrepareEntry(9, 1, 1, (RED,), None), PrepareEntry(9, 3, 2, (RED,), None)),
            10: (PrepareEntry(10, 1, 1, (RED,), None),),
        }
        scheduler._hint_memo = {8: ((), None), (9, "prepare"): ((), ()), (11, "prepare"): ((), ())}

        scheduler.forget_job(1)

        assert list(scheduler.filament_holds_snapshot()) == [2]
        assert list(scheduler.filament_priorities_snapshot()) == [2]
        assert {pid: [e.item_id for e in entries] for pid, entries in scheduler.prepare_snapshot().items()} == {9: [3]}
        assert set(scheduler._hint_memo) == {(11, "prepare")}

    def test_what_a_running_pass_notes_for_the_job_is_dropped_when_it_ends(self):
        scheduler = PrintScheduler()
        scheduler._pass_holds = {}

        scheduler.forget_job(1)

        assert scheduler._forgotten_jobs == {1}

    @pytest.mark.asyncio
    async def test_a_pass_that_read_the_job_before_the_change_does_not_bring_its_hold_back(self):
        scheduler = PrintScheduler()

        async def pass_with_a_stale_hold():
            scheduler._pass_holds[1] = [FilamentHold(1, 8, None, (RED,))]
            scheduler._pass_holds[2] = [FilamentHold(2, 8, None, (RED,))]
            scheduler.forget_job(1)
            return False

        with patch.object(scheduler, "_check_queue_pass", pass_with_a_stale_hold):
            await scheduler.check_queue()

        assert list(scheduler.filament_holds_snapshot()) == [2]
        assert scheduler._forgotten_jobs == set()
