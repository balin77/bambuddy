"""A busy printer's short spool does not hide behind "Busy".

Seen on a farm: an "Any A1" job needed 260 g of a forced colour whose only
spool, on A1 rechts, was empty. While A1 rechts stood idle the job waited for
that spool and the user was told. Once A1 rechts started another job the reason
read "Busy: A1 rechts" alone and the "To do" list lost its entry: "Busy" says
the job starts by itself once the printer is free, and it would not.

With loaded filament first (#3587) a busy printer that has every filament of the
job but too little of it is now named as a short-spool wait next to its "Busy",
its short filaments are its hold, and "Print anyway" is not offered on it while
it prints. A busy printer with enough filament stays plain "Busy"; one printing
without a forced colour stays out (#3641). The user is told about a short spool
once, whether the printer is idle or busy at the time.
"""

import json
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.filament_deficit import FilamentDeficit
from backend.app.services.notification_content import NotificationFilament
from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import (
    KIND_LOAD_FILAMENT,
    FilamentHold,
    ShortTray,
    TodoFilament,
    TodoJob,
    build_todo,
)
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _get,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)

PINK = {"slot_id": 1, "type": "PLA", "color": "#F4A7B9", "color_name": "Sakura Pink", "force_color_match": True}
# X1C-1 and X1C-2 have the pink loaded, X1C-3 blue.
LOADED = {1: "F4A7B9FF", 2: "F4A7B9FF", 3: "0000FFFF"}


def _pink_short(pid: int) -> TodoFilament:
    return TodoFilament(
        "PLA",
        "#F4A7B9",
        "Sakura Pink",
        short=True,
        short_trays=(ShortTray(0, 3, 0.0),),
        required_grams=260.0,
    )


def _status(pid):
    tray = {"id": 0, "tray_type": "PLA", "tray_color": LOADED.get(pid, "FFFFFFFF")}
    return SimpleNamespace(raw_data={"ams": [{"id": 0, "tray": [tray]}]}, state="IDLE")


def _trays():
    return patch("backend.app.services.print_scheduler.printer_manager.get_status", MagicMock(side_effect=_status))


class TestMatcher:
    async def _find(self, ctx, *, idle, short, exclude=frozenset(), overrides=(PINK,), short_is_missing=True):
        scheduler = PrintScheduler()
        holds: dict[int, list[TodoFilament]] = {}
        notice: dict[int, list[NotificationFilament]] = {}

        async def is_short(pid):
            return pid in short

        async def short_filaments(pid):
            return [_pink_short(pid)] if pid in short else []

        with ExitStack() as stack:
            stack.enter_context(
                patch("backend.app.services.print_scheduler.printer_manager.is_connected", MagicMock(return_value=True))
            )
            stack.enter_context(
                patch.object(scheduler, "_is_printer_idle", MagicMock(side_effect=lambda pid, *a, **k: idle(pid)))
            )
            stack.enter_context(_trays())
            async with ctx.session_maker() as db:
                result = await scheduler._find_idle_printer_for_model(
                    db,
                    "X1C",
                    set(exclude),
                    filament_overrides=list(overrides),
                    holds_out=holds,
                    missing_filaments=notice,
                    is_short=is_short,
                    short_filaments=short_filaments,
                    short_is_missing=short_is_missing,
                )
        return result, holds, notice

    @pytest.mark.asyncio
    async def test_a_busy_printer_with_a_short_spool_is_named_next_to_busy(self, ctx):
        # X1C-2 prints with the pink loaded but empty; X1C-1 is off the job's list (busy, no colour issue).
        (printer_id, reason), holds, notice = await self._find(ctx, idle=lambda pid: pid == 3, short={2}, exclude={1})

        assert printer_id is None
        assert reason == (
            "Waiting for filament: X1C-3 (needs PLA (Sakura Pink)) | "
            "Not enough PLA Sakura Pink on X1C-2: A4 has 0 g, the job needs 260 g | Busy: X1C-1, X1C-2"
        )
        assert holds[2] == [_pink_short(2)]
        assert holds[2][0].short
        assert set(notice) == {2, 3}

    @pytest.mark.asyncio
    async def test_the_live_case_reads_short_and_busy(self, ctx):
        # A1 Links (X1C-3 here) prints without the pink, A1 rechts (X1C-2) prints with an empty pink spool.
        (_, reason), holds, _ = await self._find(ctx, idle=lambda pid: False, short={2}, exclude={1})

        assert reason == "Not enough PLA Sakura Pink on X1C-2: A4 has 0 g, the job needs 260 g | Busy: X1C-1, X1C-2"
        assert set(holds) == {2}

    @pytest.mark.asyncio
    async def test_a_busy_printer_with_enough_left_stays_plain_busy(self, ctx):
        (_, reason), holds, notice = await self._find(ctx, idle=lambda pid: False, short=set())

        assert reason == "Busy: X1C-1, X1C-2"
        assert holds == {}
        assert notice == {}

    @pytest.mark.asyncio
    async def test_a_busy_printer_without_the_colour_stays_out(self, ctx):
        # X1C-3 prints with blue: is_short would say anything, it is no short spool (#3641).
        (_, reason), holds, _ = await self._find(ctx, idle=lambda pid: False, short={3})

        assert reason == "Busy: X1C-1, X1C-2"
        assert holds == {}

    @pytest.mark.asyncio
    async def test_mixed_printers(self, ctx):
        # X1C-1 busy and short, X1C-2 busy with enough, X1C-3 idle without the colour.
        (_, reason), holds, _ = await self._find(ctx, idle=lambda pid: pid == 3, short={1})

        assert reason == (
            "Waiting for filament: X1C-3 (needs PLA (Sakura Pink)) | "
            "Not enough PLA Sakura Pink on X1C-1: A4 has 0 g, the job needs 260 g | Busy: X1C-1, X1C-2"
        )
        assert set(holds) == {1, 3}
        assert holds[1][0].short and not holds[3][0].short

    @pytest.mark.asyncio
    async def test_a_job_without_forced_colours_names_a_busy_short_printer_too(self, ctx):
        (_, reason), holds, _ = await self._find(ctx, idle=lambda pid: False, short={1}, overrides=())

        assert (
            reason == "Not enough PLA Sakura Pink on X1C-1: A4 has 0 g, the job needs 260 g | Busy: X1C-1, X1C-2, X1C-3"
        )
        assert set(holds) == {1}

    @pytest.mark.asyncio
    async def test_without_loaded_filament_first_busy_stays_busy(self, ctx):
        # The job is staged on a short printer then (#3137) and its own hold names the spool.
        (_, reason), holds, _ = await self._find(ctx, idle=lambda pid: False, short={1, 2}, short_is_missing=False)

        assert reason == "Busy: X1C-1, X1C-2"
        assert holds == {}


_DEFICIT = [
    FilamentDeficit(slot_id=1, ams_id=0, tray_id=3, filament_type="PLA", required_grams=260.0, remaining_grams=0.0)
]


def _deficit_for(item_ids):
    async def deficit(db, item, *, printer_id=None, ams_mapping=None, require_known=False):
        return list(_DEFICIT) if item.id in item_ids else []

    return patch("backend.app.services.print_scheduler.compute_deficit_for_queue_item", AsyncMock(side_effect=deficit))


def _mapping():
    return patch.object(PrintScheduler, "_compute_ams_mapping_for_printer", AsyncMock(return_value=[3]))


class TestPinnedJob:
    @pytest.mark.asyncio
    async def test_a_pinned_job_on_a_busy_printer_names_its_short_spool(self, ctx):
        await _mode(ctx)
        item_id = await _add_item(ctx, printer_id=1)
        scheduler = PrintScheduler()
        waiting = AsyncMock()

        await _run(
            ctx, scheduler, waiting=waiting, idle=lambda pid: False, extra_patches=[_deficit_for({item_id}), _mapping()]
        )

        reason = (await _get(ctx, item_id)).waiting_reason
        assert reason == "Waiting for filament: PLA (0 g left, needs 260 g) | Busy: X1C-1 · priority in 38 h"
        (hold,) = scheduler.filament_holds_snapshot()[item_id]
        assert hold.printer_id == 1 and hold.filaments[0].short
        # The short spool is told once, in the To do list's words.
        assert [c.kwargs["waiting_reason"] for c in waiting.await_args_list] == [
            "Not enough PLA on X1C-1: A4 has 0 g, the job needs 260 g"
        ]

    @pytest.mark.asyncio
    async def test_a_pinned_job_with_enough_left_reads_busy(self, ctx):
        await _mode(ctx)
        item_id = await _add_item(ctx, printer_id=1)

        result = await _run(
            ctx, PrintScheduler(), idle=lambda pid: False, extra_patches=[_deficit_for(set()), _mapping()]
        )

        assert (await _get(ctx, item_id)).waiting_reason == "Busy: X1C-1"
        result.waiting.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_the_job_behind_it_on_that_printer_reads_plain_busy(self, ctx):
        await _mode(ctx)
        short_item = await _add_item(ctx, printer_id=1, position=1)
        behind = await _add_item(ctx, printer_id=1, position=2)

        await _run(
            ctx, PrintScheduler(), idle=lambda pid: False, extra_patches=[_deficit_for({short_item}), _mapping()]
        )

        assert (await _get(ctx, short_item)).waiting_reason.startswith("Waiting for filament: PLA (0 g left")
        assert (await _get(ctx, behind)).waiting_reason == "Busy: X1C-1"

    @pytest.mark.asyncio
    async def test_without_loaded_filament_first_a_pinned_job_reads_busy(self, ctx):
        await _mode(ctx, on=False)
        item_id = await _add_item(ctx, printer_id=1)

        await _run(ctx, PrintScheduler(), idle=lambda pid: False, extra_patches=[_deficit_for({item_id}), _mapping()])

        assert (await _get(ctx, item_id)).waiting_reason == "Busy: X1C-1"

    @pytest.mark.asyncio
    async def test_print_anyway_reads_busy(self, ctx):
        await _mode(ctx)
        item_id = await _add_item(ctx, printer_id=1, skip_filament_check=True)

        await _run(ctx, PrintScheduler(), idle=lambda pid: False, extra_patches=[_deficit_for({item_id}), _mapping()])

        assert (await _get(ctx, item_id)).waiting_reason == "Busy: X1C-1"


class TestNotifications:
    @pytest.mark.asyncio
    async def test_idle_short_then_busy_short_then_idle_short_tells_once(self, ctx):
        # The farm's case over many passes: A1 rechts idle and short, then busy
        # with another job and still short, then idle again. One notice in all.
        await _mode(ctx)
        item_id = await _add_item(ctx, filament_overrides=json.dumps([PINK]))
        scheduler = PrintScheduler()
        waiting = AsyncMock()
        short = {item_id: {2}}
        phases = [
            # X1C-3 prints without the pink: it stays out of the reason (#3641).
            (
                lambda pid: pid == 2,
                "Not enough PLA Sakura Pink on X1C-2: A4 has 0 g, the job needs 260 g | Busy: X1C-1",
            ),
            (
                lambda pid: False,
                "Not enough PLA Sakura Pink on X1C-2: A4 has 0 g, the job needs 260 g | Busy: X1C-1, X1C-2",
            ),
            (
                lambda pid: pid == 2,
                "Not enough PLA Sakura Pink on X1C-2: A4 has 0 g, the job needs 260 g | Busy: X1C-1",
            ),
        ]
        for idle, expected in phases:
            for _ in range(3):
                await _run(
                    ctx,
                    scheduler,
                    waiting=waiting,
                    short=short,
                    idle=idle,
                    real_short=False,
                    extra_patches=[_trays(), _short_filaments()],
                )
                reason = (await _get(ctx, item_id)).waiting_reason
                assert reason == f"{expected} · priority in 38 h"
                assert {h.printer_id for h in scheduler.filament_holds_snapshot()[item_id]} == {2}

        assert waiting.await_count == 1

    @pytest.mark.asyncio
    async def test_busy_only_then_busy_short_tells_once(self, ctx):
        await _mode(ctx, hours="None")
        item_id = await _add_item(
            ctx, filament_overrides=json.dumps([PINK]), waiting_reason="Busy: X1C-1, X1C-2, X1C-3"
        )
        scheduler = PrintScheduler()
        waiting = AsyncMock()

        for _ in range(3):
            await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False, extra_patches=[_trays()])
        assert (await _get(ctx, item_id)).waiting_reason == "Busy: X1C-1, X1C-2"
        waiting.assert_not_awaited()

        # The spool on X1C-2 turns out short while it prints.
        for _ in range(4):
            await _run(
                ctx,
                scheduler,
                waiting=waiting,
                short={item_id: {2}},
                idle=lambda pid: False,
                extra_patches=[_trays(), _short_filaments()],
            )
        assert (
            await _get(ctx, item_id)
        ).waiting_reason == "Not enough PLA Sakura Pink on X1C-2: A4 has 0 g, the job needs 260 g | Busy: X1C-1, X1C-2"
        assert waiting.await_count == 1
        assert "Not enough PLA Sakura Pink on X1C-2" in waiting.await_args.kwargs["waiting_reason"]

        # Enough again: plain Busy, and nothing is told.
        for _ in range(2):
            await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: False, extra_patches=[_trays()])
        assert (await _get(ctx, item_id)).waiting_reason == "Busy: X1C-1, X1C-2"
        assert waiting.await_count == 1


def _short_filaments():
    async def short_filaments(self, db, item, pid):
        return [_pink_short(pid)]

    return patch.object(PrintScheduler, "_short_filaments_on", short_filaments)


def _todo(holds, printing, *, pinned=None, idle=()):
    job = TodoJob(
        7, "BabyMushroom", frozenset({1, 2}) if pinned is None else frozenset({pinned}), pinned, "a1", "A1", False, True
    )
    return build_todo(
        [job],
        {1: "A1 Links", 2: "A1 rechts"},
        {7: holds},
        [],
        {},
        [],
        idle_printers=idle,
        printing=printing,
    )


def _jobs(todo):
    return [
        (entry, job)
        for group in todo["groups"]
        for entry in group["entries"]
        if entry["kind"] == KIND_LOAD_FILAMENT
        for job in entry["jobs"]
    ]


class TestTodo:
    SHORT = (_pink_short(2),)
    MISSING = (TodoFilament("PLA", "#F4A7B9", "Sakura Pink"),)

    def test_the_busy_printer_gets_a_load_entry_without_print_anyway(self):
        todo = _todo([FilamentHold(7, 2, "A1", self.SHORT)], printing={1, 2})

        ((entry, job),) = _jobs(todo)
        assert [p["id"] for p in entry["printers"]] == [2]
        assert entry["filaments"][0]["type"] == "PLA"
        assert job["short_only_printer_ids"] == []
        assert job["short_only"] is False
        assert job["can_start"] is False
        assert job["anyway_when_free"] is True

    def test_print_anyway_comes_back_when_the_printer_is_idle(self):
        todo = _todo([FilamentHold(7, 2, "A1", self.SHORT)], printing={1}, idle={2})

        ((_entry, job),) = _jobs(todo)
        assert job["short_only_printer_ids"] == [2]
        assert job["can_start"] is True
        assert "anyway_when_free" not in job

    def test_a_missing_filament_promises_no_print_anyway(self):
        todo = _todo([FilamentHold(7, 2, "A1", self.MISSING)], printing={1, 2})

        assert all("anyway_when_free" not in job for _entry, job in _jobs(todo))

    def test_who_may_not_start_the_job_is_promised_nothing(self):
        job = TodoJob(7, "BabyMushroom", frozenset({2}), 2, "a1", "A1", False, False)
        todo = build_todo(
            [job], {2: "A1 rechts"}, {7: [FilamentHold(7, 2, None, self.SHORT)]}, [], {}, [], printing={2}
        )

        ((_entry, listed),) = _jobs(todo)
        assert "anyway_when_free" not in listed

    def test_print_anyway_stays_on_the_idle_printer_of_two_short_ones(self):
        holds = [FilamentHold(7, 1, "A1", (_pink_short(1),)), FilamentHold(7, 2, "A1", self.SHORT)]
        todo = _todo(holds, printing={2}, idle={1})

        offered = {pid for _entry, job in _jobs(todo) for pid in job["short_only_printer_ids"]}
        assert offered == {1}
        # The busy one's entry does not start the job without a printer either.
        assert all(job["short_only_printer_ids"] or not job["short_only"] for _entry, job in _jobs(todo))

    def test_a_pinned_job_on_a_printing_printer_has_no_print_anyway(self):
        todo = _todo([FilamentHold(7, 2, None, self.SHORT)], printing={2}, pinned=2)

        ((_entry, job),) = _jobs(todo)
        assert job["short_only"] is False
        assert job["short_only_printer_ids"] == []
        assert job["can_start"] is False
        assert job["anyway_when_free"] is True

    def test_a_pinned_job_on_an_idle_printer_keeps_print_anyway(self):
        todo = _todo([FilamentHold(7, 2, None, self.SHORT)], printing=(), pinned=2, idle={2})

        ((_entry, job),) = _jobs(todo)
        assert job["short_only"] is True
        assert job["short_only_printer_ids"] == [2]
        assert job["can_start"] is True


class TestTodoAfterAPass:
    @pytest.mark.asyncio
    async def test_the_pass_feeds_a_load_entry_for_the_busy_printer(self, ctx):
        await _mode(ctx)
        item_id = await _add_item(ctx, filament_overrides=json.dumps([PINK]))
        scheduler = PrintScheduler()

        await _run(
            ctx,
            scheduler,
            short={item_id: {2}},
            idle=lambda pid: False,
            extra_patches=[_trays(), _short_filaments()],
        )

        job = TodoJob(item_id, "job", frozenset({1, 2, 3}), None, "x1c", "X1C", False, True)
        todo = build_todo(
            [job],
            {1: "X1C-1", 2: "X1C-2", 3: "X1C-3"},
            scheduler.filament_holds_snapshot(),
            [],
            {},
            [],
            printing={1, 2, 3},
        )
        ((entry, listed),) = _jobs(todo)
        assert [p["id"] for p in entry["printers"]] == [2]
        assert [(f["type"], f["color"]) for f in entry["filaments"]] == [("PLA", "#F4A7B9")]
        assert listed["can_start"] is False


class TestTakenPrinters:
    @pytest.mark.asyncio
    async def test_a_printer_kept_free_for_another_job_is_taken_and_offers_no_print_anyway(self, ctx):
        # A has priority and keeps X1C-1, the only idle printer, free. B is short on
        # X1C-1 alone: it is named there, but Print anyway would bind B behind A.
        await _mode(ctx)
        job_a = await _add_item(ctx, position=1, age_hours=49)
        job_b = await _add_item(ctx, position=2, age_hours=1)
        short = {job_a: {1, 2, 3}, job_b: {1}}
        scheduler = PrintScheduler()

        await _run(ctx, scheduler, short=short, idle=lambda pid: pid == 1, extra_patches=[_short_filaments()])

        assert 1 in scheduler.taken_printers_snapshot()
        jobs = [
            TodoJob(job_a, "A", frozenset({1, 2, 3}), None, "x1c", "X1C", False, True),
            TodoJob(job_b, "B", frozenset({1, 2, 3}), None, "x1c", "X1C", False, True),
        ]
        todo = build_todo(
            jobs,
            {1: "X1C-1", 2: "X1C-2", 3: "X1C-3"},
            scheduler.filament_holds_snapshot(),
            [],
            {},
            [],
            idle_printers={1},
            printing={2, 3} | scheduler.taken_printers_snapshot(),
        )
        offered = {(job["id"], pid) for _entry, job in _jobs(todo) for pid in job["short_only_printer_ids"]}
        assert (job_b, 1) not in offered
        assert all(not (job["id"] == job_b and job["can_start"]) for _entry, job in _jobs(todo))

    @pytest.mark.asyncio
    async def test_a_free_printer_is_not_taken(self, ctx):
        await _mode(ctx)
        await _add_item(ctx, position=1, age_hours=1)
        scheduler = PrintScheduler()

        await _run(ctx, scheduler, short={1, 2, 3}, idle=lambda pid: pid == 1, extra_patches=[_short_filaments()])

        assert 1 not in scheduler.taken_printers_snapshot()
