"""A model job waiting for a short spool says which filament, slot and grams.

Seen on a farm: "Waiting for filament: A1 Links (needs more filament) | Busy:
A1 Links, A1 rechts · has priority" said neither which filament, nor where, nor
how much. The queue row now names it as the short-spool notification does:
"Not enough PLA Cotton White on A1 Links: A3 has 68 g, the job needs 236 g",
one clause per printer and filament, from what the matcher's short check found.

Reasons saved in the old words are still understood until a pass rewrites them,
and the rewording itself is no news: neither the first pass after the upgrade
nor the grams of a printing printer's spool going down tell anyone anything.
"""

import json
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import (
    PrintScheduler,
    _filament_notice_key,
    _is_filament_wait,
    _names_short_spool,
    _short_wait_clauses,
    _wait_ask_kinds,
    _what_wait_asks,
    _without_filament_wait,
)
from backend.app.services.queue_todo import (
    KIND_LOAD_FILAMENT,
    ShortTray,
    TodoFilament,
    TodoJob,
    build_todo,
)
from backend.tests.unit.test_scheduler_busy_short_spool import PINK, _trays
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _get,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)


def _pink(remaining: float = 0.0, tray: int = 3) -> TodoFilament:
    return TodoFilament(
        "PLA",
        "#F4A7B9",
        "Sakura Pink",
        short=True,
        short_trays=(ShortTray(0, tray, remaining),),
        required_grams=260.0,
    )


_BLACK = TodoFilament("PETG", "#000000", "Black", short=True, short_trays=(ShortTray(1, 0, 50.0),), required_grams=90.0)

OLD_BUSY_SHORT = "Waiting for filament: X1C-2 (needs more filament) | Busy: X1C-1, X1C-2"
NEW_BUSY_SHORT = "Not enough PLA Sakura Pink on X1C-2: A4 has 0 g, the job needs 260 g | Busy: X1C-1, X1C-2"


async def _find(ctx, *, idle, short, exclude=frozenset(), overrides=(PINK,), filaments=None):
    """The matcher with loaded filament first: ``short`` printers have ``filaments(pid)`` short."""
    scheduler = PrintScheduler()
    filaments = filaments or (lambda pid: [_pink()])

    async def is_short(pid):
        return pid in short

    async def short_filaments(pid):
        return filaments(pid) if pid in short else []

    with ExitStack() as stack:
        stack.enter_context(
            patch("backend.app.services.print_scheduler.printer_manager.is_connected", MagicMock(return_value=True))
        )
        stack.enter_context(
            patch.object(scheduler, "_is_printer_idle", MagicMock(side_effect=lambda pid, *a, **k: idle(pid)))
        )
        stack.enter_context(_trays())
        async with ctx.session_maker() as db:
            return await scheduler._find_idle_printer_for_model(
                db,
                "X1C",
                set(exclude),
                filament_overrides=list(overrides),
                is_short=is_short,
                short_filaments=short_filaments,
                short_is_missing=True,
            )


class TestWording:
    @pytest.mark.asyncio
    async def test_a_busy_short_printer_names_filament_slot_and_grams_next_to_busy(self, ctx):
        printer_id, reason = await _find(ctx, idle=lambda pid: False, short={2}, exclude={1})

        assert printer_id is None
        assert reason == NEW_BUSY_SHORT
        assert "more filament" not in reason

    @pytest.mark.asyncio
    async def test_an_idle_short_printer(self, ctx):
        # Without a forced colour every printer has the job's filament; only X1C-2 is short, the others print.
        printer_id, reason = await _find(ctx, idle=lambda pid: pid == 2, short={2}, exclude={1, 3}, overrides=())

        assert printer_id is None
        assert reason == "Not enough PLA Sakura Pink on X1C-2: A4 has 0 g, the job needs 260 g | Busy: X1C-1, X1C-3"

    @pytest.mark.asyncio
    async def test_two_short_printers_get_a_clause_each(self, ctx):
        printer_id, reason = await _find(
            ctx,
            idle=lambda pid: pid != 3,
            short={1, 2},
            exclude={3},
            overrides=(),
            filaments=lambda pid: [_pink(remaining=12.0 * pid, tray=pid)],
        )

        assert printer_id is None
        assert reason == (
            "Not enough PLA Sakura Pink on X1C-1: A2 has 12 g, the job needs 260 g"
            " | Not enough PLA Sakura Pink on X1C-2: A3 has 24 g, the job needs 260 g"
            " | Busy: X1C-3"
        )

    @pytest.mark.asyncio
    async def test_two_short_filaments_on_one_printer_get_a_clause_each(self, ctx):
        printer_id, reason = await _find(
            ctx, idle=lambda pid: True, short={1, 2, 3}, overrides=(), filaments=lambda pid: [_pink(), _BLACK]
        )

        assert printer_id is None
        clauses = reason.split(" | ")
        assert clauses[:2] == [
            "Not enough PLA Sakura Pink on X1C-1: A4 has 0 g, the job needs 260 g",
            "Not enough PETG Black on X1C-1: B1 has 50 g, the job needs 90 g",
        ]
        assert len(clauses) == 6
        assert "; " not in reason

    @pytest.mark.asyncio
    async def test_a_colour_to_load_keeps_its_clause_and_the_short_printer_gets_its_own(self, ctx):
        # X1C-3 idle with blue lacks the pink; X1C-2 prints with the pink, too little of it.
        printer_id, reason = await _find(ctx, idle=lambda pid: pid == 3, short={2}, exclude={1})

        assert printer_id is None
        assert reason == (
            "Waiting for filament: X1C-3 (needs PLA (Sakura Pink))"
            " | Not enough PLA Sakura Pink on X1C-2: A4 has 0 g, the job needs 260 g"
            " | Busy: X1C-1, X1C-2"
        )

    def test_an_unread_short_check_names_the_printer_alone(self):
        assert _short_wait_clauses("A1 Links", []) == ["Not enough filament on A1 Links"]

    def test_an_unknown_amount_names_the_slot(self):
        unknown = TodoFilament("PLA", "#FFFFFF", "Cotton White", short=True, short_trays=(ShortTray(0, 2, None),))
        assert _short_wait_clauses("A1 Links", [unknown]) == ["Not enough PLA Cotton White in A3 on A1 Links"]


class TestDetectors:
    """Everything that read "(needs more filament)" reads the new clause too, and the old one still."""

    @pytest.mark.parametrize(
        "reason",
        [
            NEW_BUSY_SHORT,
            f"{NEW_BUSY_SHORT} · has priority",
            "Not enough filament on X1C-2",
            "Waiting for filament: X1C-3 (needs PLA (Red)) | Not enough PLA Red on X1C-2: A1 has 5 g, the job needs 9 g",
            "No matching material/color. Waiting on PLA (Red) | Not enough PLA Red on X1C-2: A1 has 5 g, the job needs 9 g",
            "P1S: Busy: P1; X1C: Not enough PLA on X1C-1: A1 has 5 g, the job needs 9 g",
            # Saved before the upgrade.
            OLD_BUSY_SHORT,
            "Waiting for filament: X1C-1 (needs more filament); X1C-2 (needs PLA #FFFFFF)",
        ],
    )
    def test_a_short_spool_is_seen(self, reason):
        assert _names_short_spool(reason)
        assert _is_filament_wait(reason)

    @pytest.mark.parametrize(
        "reason",
        [
            None,
            "",
            "Busy: X1C-1, X1C-2",
            "Waiting for filament: X1C-1 (needs PLA #FFFFFF)",
            "Waiting for filament: PLA (20 g left, needs 300 g) | Busy: X1C-1",
            "Offline: X1C-1",
            "Busy: Not enough room",
        ],
    )
    def test_no_short_spool_is_seen_where_there_is_none(self, reason):
        assert not _names_short_spool(reason)

    def test_the_short_clause_is_a_filament_wait(self):
        assert _is_filament_wait(NEW_BUSY_SHORT)
        assert _is_filament_wait("Not enough PLA on X1C-1: A1 has 5 g, the job needs 9 g")

    def test_the_short_clause_goes_with_the_filament_wait(self):
        assert _without_filament_wait(NEW_BUSY_SHORT) == "Busy: X1C-1, X1C-2"
        assert _without_filament_wait(f"{NEW_BUSY_SHORT} | Offline: X1C-3") == "Busy: X1C-1, X1C-2 | Offline: X1C-3"
        assert (
            _without_filament_wait("P1S: Offline: P1; X1C: Not enough PLA on X1C-1: A1 has 5 g, the job needs 9 g")
            == "P1S: Offline: P1"
        )

    def test_the_grams_ask_nothing_new(self):
        later = NEW_BUSY_SHORT.replace("has 0 g", "has 3 g")
        assert _what_wait_asks(later) == _what_wait_asks(NEW_BUSY_SHORT)
        assert _wait_ask_kinds(later) == _wait_ask_kinds(NEW_BUSY_SHORT)

    def test_the_new_words_ask_what_the_old_ones_did(self):
        assert _what_wait_asks(NEW_BUSY_SHORT) == _what_wait_asks(OLD_BUSY_SHORT)
        assert _wait_ask_kinds(NEW_BUSY_SHORT) == _wait_ask_kinds(OLD_BUSY_SHORT)
        # Two printers' spools ask what one does.
        two = "Not enough PLA on X1C-1: A1 has 5 g, the job needs 9 g | Not enough PLA on X1C-2: A1 has 7 g, the job needs 9 g"
        assert _wait_ask_kinds(two) == _wait_ask_kinds(OLD_BUSY_SHORT)
        assert _what_wait_asks(two) == _what_wait_asks(OLD_BUSY_SHORT)

    def test_the_notice_key_of_copies_ignores_the_grams(self):
        item = SimpleNamespace(library_file_id=1, archive_id=None)
        later = NEW_BUSY_SHORT.replace("has 0 g", "has 3 g")
        assert _filament_notice_key(None, "X1C", later, item) == _filament_notice_key(None, "X1C", NEW_BUSY_SHORT, item)

    def test_the_notice_key_still_tells_two_jobs_short_on_two_printers_apart(self):
        item = SimpleNamespace(library_file_id=1, archive_id=None)
        on_p1 = "Not enough PLA Red on P1: A1 has 5 g, the job needs 9 g | Offline, no Auto On smart plug: P3"
        on_p2 = "Not enough PETG Black on P2: B1 has 5 g, the job needs 9 g | Offline, no Auto On smart plug: P3"
        assert _filament_notice_key(None, "X1C", on_p1, item) != _filament_notice_key(None, "X1C", on_p2, item)

    def test_a_short_spool_of_a_told_out_of_stock_filament_is_no_restock(self):
        # The out-of-stock notice for PLA (Sakura Pink) was sent; the reason now names only the
        # short pink spool on X1C-2 (the printer lacking the colour prints). That is no "in stock again".
        scheduler = PrintScheduler()
        scheduler._out_of_stock_notified[1] = frozenset({"PLA Sakura Pink"})
        assert not scheduler._names_told_shortage(1, NEW_BUSY_SHORT)
        assert scheduler._names_told_shortage(1, "Waiting for filament: X1C-3 (needs PLA (Sakura Pink))")

    @pytest.mark.parametrize("reason", [NEW_BUSY_SHORT, OLD_BUSY_SHORT])
    @pytest.mark.asyncio
    async def test_print_anyway_asks_the_printers_for_either_wording(self, reason):
        # model_job_filament_deficit: the short spools of the job's printers, asked only
        # when the reason says one is short.
        item = SimpleNamespace(
            skip_filament_check=False,
            printer_id=None,
            target_model="X1C",
            variants=[],
            waiting_reason=reason,
            created_by_id=None,
        )
        candidates = MagicMock(return_value=[])
        with patch("backend.app.services.print_scheduler._candidates_for", candidates):
            assert await PrintScheduler().model_job_filament_deficit(MagicMock(), item) == []
        candidates.assert_called_once()

    @pytest.mark.asyncio
    async def test_print_anyway_asks_nothing_for_a_busy_only_job(self):
        item = SimpleNamespace(
            skip_filament_check=False,
            printer_id=None,
            target_model="X1C",
            variants=[],
            waiting_reason="Busy: X1C-1",
            created_by_id=None,
        )
        candidates = MagicMock(return_value=[])
        with patch("backend.app.services.print_scheduler._candidates_for", candidates):
            assert await PrintScheduler().model_job_filament_deficit(MagicMock(), item) == []
        candidates.assert_not_called()


def _short_filaments(grams: list[float]):
    """The short check's filaments, the pink spool losing grams on every call (a printing printer)."""
    left = list(grams)

    async def short_filaments(self, db, item, pid):
        return [_pink(remaining=left.pop(0) if len(left) > 1 else left[0])]

    return patch.object(PrintScheduler, "_short_filaments_on", short_filaments)


class TestNoNoticeForTheRewording:
    """The upgrade rewrites every short-spool reason on its first pass; nobody is told about that."""

    @pytest.mark.parametrize(
        ("hours", "age", "suffix"),
        [("48", 10, " · priority in 38 h"), ("48", 49, " · has priority"), ("None", 10, "")],
    )
    @pytest.mark.asyncio
    async def test_an_old_reason_is_reworded_quietly(self, ctx, hours, age, suffix):
        await _mode(ctx, hours=hours)
        item_id = await _add_item(
            ctx,
            filament_overrides=json.dumps([PINK]),
            age_hours=age,
            waiting_reason=f"{OLD_BUSY_SHORT}{suffix}",
        )
        scheduler = PrintScheduler()
        waiting = AsyncMock()

        for _ in range(4):
            await _run(
                ctx,
                scheduler,
                waiting=waiting,
                short={item_id: {2}},
                idle=lambda pid: False,
                extra_patches=[_trays(), _short_filaments([0.0])],
            )
            assert (await _get(ctx, item_id)).waiting_reason == f"{NEW_BUSY_SHORT}{suffix}"

        waiting.assert_not_awaited()

    @pytest.mark.parametrize(("hours", "age", "suffix"), [("48", 10, " · priority in 38 h"), ("None", 10, "")])
    @pytest.mark.asyncio
    async def test_a_new_reason_saved_before_a_restart_is_not_told_again(self, ctx, hours, age, suffix):
        await _mode(ctx, hours=hours)
        item_id = await _add_item(
            ctx,
            filament_overrides=json.dumps([PINK]),
            age_hours=age,
            # Saved when the spool still had 9 g; it has none left now.
            waiting_reason=f"{NEW_BUSY_SHORT.replace('has 0 g', 'has 9 g')}{suffix}",
        )
        waiting = AsyncMock()

        # A fresh scheduler each pass, as after a restart.
        for _ in range(3):
            await _run(
                ctx,
                PrintScheduler(),
                waiting=waiting,
                short={item_id: {2}},
                idle=lambda pid: False,
                extra_patches=[_trays(), _short_filaments([0.0])],
            )

        assert (await _get(ctx, item_id)).waiting_reason == f"{NEW_BUSY_SHORT}{suffix}"
        waiting.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_grams_going_down_while_the_printer_prints_tell_once(self, ctx):
        # A new short spool is told once, as before; its grams changing pass after pass are not news.
        await _mode(ctx)
        item_id = await _add_item(ctx, filament_overrides=json.dumps([PINK]))
        scheduler = PrintScheduler()
        waiting = AsyncMock()

        reasons = []
        with _short_filaments([40.0, 30.0, 20.0, 10.0, 5.0]):
            for _ in range(5):
                await _run(
                    ctx,
                    scheduler,
                    waiting=waiting,
                    short={item_id: {2}},
                    idle=lambda pid: False,
                    extra_patches=[_trays()],
                )
                reasons.append((await _get(ctx, item_id)).waiting_reason)

        assert len(set(reasons)) > 1
        assert all(r.startswith("Not enough PLA Sakura Pink on X1C-2: A4 has ") for r in reasons)
        assert waiting.await_count == 1


class TestTodoAfterTheNewWording:
    @pytest.mark.asyncio
    async def test_an_idle_short_printer_still_offers_print_anyway(self, ctx):
        # The To do list reads the holds, not the words: the rewording leaves it as it was.
        await _mode(ctx)
        item_id = await _add_item(ctx)
        scheduler = PrintScheduler()

        await _run(
            ctx,
            scheduler,
            short={item_id: {2}},
            idle=lambda pid: pid == 2,
            connected=lambda pid: pid == 2,
            extra_patches=[_trays(), _short_filaments([0.0])],
        )
        assert (await _get(ctx, item_id)).waiting_reason.startswith("Not enough PLA Sakura Pink on X1C-2: ")

        job = TodoJob(item_id, "job", frozenset({1, 2, 3}), None, "x1c", "X1C", False, True)
        todo = build_todo(
            [job],
            {1: "X1C-1", 2: "X1C-2", 3: "X1C-3"},
            scheduler.filament_holds_snapshot(),
            [],
            {},
            [],
            idle_printers={2},
            printing=(),
        )
        jobs = [
            job
            for group in todo["groups"]
            for entry in group["entries"]
            if entry["kind"] == KIND_LOAD_FILAMENT
            for job in entry["jobs"]
        ]
        assert [j["short_only"] for j in jobs] == [True]
        assert jobs[0]["short_only_printer_ids"] == [2]
