"""A busy printer with a job's forced colour does not hide an idle one without it (#3888).

A model job with a forced colour waited on "Busy: A1 Links" alone when A1 Links
was printing with the colour loaded and A1 rechts stood idle without it: the
idle printer was in neither the reason nor the filament holds, so the "To do"
list had nothing to load on it. The idle printer is named next to the busy one
now, and its hold feeds the "To do" list. A printer printing without the colour
stays out, as before (#3641), and so does one about to print. Two printers
without the colour that take turns standing idle are told once.
"""

import json
import time
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import update

from backend.app.models.print_queue import PrintQueueVariant
from backend.app.services.inventory_stock import StockEntry
from backend.app.services.print_scheduler import (
    _HAS_PRIORITY,
    _NO_STOCK_SUFFIX,
    PrintScheduler,
    _refused_upload_hold_reason,
    _what_wait_asks,
)
from backend.app.services.queue_todo import TodoFilament
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _dispatched,
    _get,
    _mode,
    _run,
    _set,
    ctx,  # noqa: F401 - fixture
)

RED = {"slot_id": 1, "type": "PLA", "color": "#FF0000", "color_name": "Red", "force_color_match": True}
GREEN = {**RED, "color": "#00FF00", "color_name": "Green"}
RED_TODO = TodoFilament("PLA", "#FF0000", "Red")
ENTRIES = "backend.app.services.print_scheduler.PrintScheduler._stock_entries"
OUT_OF_STOCK = "backend.app.services.notification_service.notification_service.on_filament_out_of_stock"
WAITING = "Waiting for filament: X1C-2 (needs PLA (Red)); X1C-3 (needs PLA (Red))"

# X1C-1 has the red, X1C-2 and X1C-3 blue.
LOADED = {1: "FF0000FF", 2: "0000FFFF", 3: "0000FFFF"}


def _status(pid):
    loaded = LOADED.get(pid, "FFFFFFFF")
    colours = (loaded,) if isinstance(loaded, str) else loaded
    trays = [{"id": i, "tray_type": "PLA", "tray_color": colour} for i, colour in enumerate(colours)]
    return SimpleNamespace(raw_data={"ams": [{"id": 0, "tray": trays}]}, state="IDLE")


def _trays():
    return patch("backend.app.services.print_scheduler.printer_manager.get_status", MagicMock(side_effect=_status))


def _no_stock():
    return patch(ENTRIES, AsyncMock(return_value=[StockEntry("PLA", "#FF0000", "", "", "", None, None, None, 0, 0.0)]))


class TestMatcher:
    async def _find(
        self, ctx, *, idle, connected=lambda pid: True, exclude=frozenset(), scheduler=None, extra=(), about=None
    ):
        scheduler = scheduler or PrintScheduler()
        holds: dict[int, list[TodoFilament]] = {}
        out_of_stock: list[str] = []
        with ExitStack() as stack:
            stack.enter_context(
                patch(
                    "backend.app.services.print_scheduler.printer_manager.is_connected",
                    MagicMock(side_effect=connected),
                )
            )
            if idle is not None:  # None: the scheduler's own check, with its plate gate
                stack.enter_context(
                    patch.object(scheduler, "_is_printer_idle", MagicMock(side_effect=lambda pid, *a, **k: idle(pid)))
                )
            for p in (_trays(), *extra):
                stack.enter_context(p)
            async with ctx.session_maker() as db:
                result = await scheduler._find_idle_printer_for_model(
                    db,
                    "X1C",
                    set(exclude),
                    filament_overrides=[RED],
                    holds_out=holds,
                    out_of_stock=out_of_stock,
                    about_to_print=about,
                )
        return result, holds, out_of_stock

    @pytest.mark.asyncio
    async def test_the_idle_printers_without_the_colour_are_named_next_to_an_offline_one(self, ctx):
        # X1C-1 is switched off with the red loaded: Bambuddy switches it on by itself.
        (printer_id, reason), holds, _ = await self._find(
            ctx, idle=lambda pid: pid != 1, connected=lambda pid: pid != 1
        )

        assert printer_id is None
        assert reason == f"{WAITING} | Offline: X1C-1"
        assert holds == {2: [RED_TODO], 3: [RED_TODO]}

    @pytest.mark.asyncio
    @pytest.mark.parametrize("exclude", [{1}, {1, 2}], ids=["free", "excluded"])
    @pytest.mark.parametrize("state", ["FINISH", "RUNNING"])
    async def test_a_printer_waiting_for_plate_confirmation_is_named(self, ctx, exclude, state):
        # The scheduler's own idle check: the plate gate holds the job on X1C-2,
        # not the spool change. One that prints is busy, whatever its plate flag says.
        def status(pid):
            return SimpleNamespace(**{**vars(_status(pid)), "state": state if pid == 2 else "IDLE"})

        manager = "backend.app.services.print_scheduler.printer_manager"
        (_, reason), holds, _ = await self._find(
            ctx,
            idle=None,
            exclude=exclude,
            extra=(
                patch(f"{manager}.get_status", MagicMock(side_effect=status)),
                patch(f"{manager}.is_awaiting_plate_clear", MagicMock(side_effect={2}.__contains__)),
            ),
        )

        if state == "FINISH":
            assert reason == f"{WAITING} | Busy: X1C-1"
            assert set(holds) == {2, 3}
        else:
            assert reason == "Waiting for filament: X1C-3 (needs PLA (Red)) | Busy: X1C-1"
            assert set(holds) == {3}


class TestAboutToPrint:
    """A printer out of the search only because it is about to print still reads idle
    over MQTT. The colour is not named for it: it is about to start a print."""

    REASON = "Waiting for filament: X1C-3 (needs PLA (Red)) | Busy: X1C-1"

    @pytest.mark.asyncio
    async def test_kept_free_for_a_job_waiting_for_filament(self, ctx):
        # A job past its wait limit needs green, which no printer has: it keeps an
        # idle X1C free. The red job behind it does not ask for red on that printer.
        await _mode(ctx)
        await _add_item(ctx, filament_overrides=json.dumps([GREEN]), position=1, age_hours=49)
        scheduler = PrintScheduler()
        item_id = await self._pass(ctx, scheduler)

        reason = (await _get(ctx, item_id)).waiting_reason
        named = {pid for pid in (2, 3) if f"X1C-{pid} (needs" in reason}
        assert len(named) == 1, reason
        assert sorted(h.printer_id for h in scheduler.filament_holds_snapshot()[item_id]) == sorted(named)

    async def _pass(self, ctx, scheduler, extra=()):
        item_id = await _add_item(ctx, filament_overrides=json.dumps([RED]), position=2)
        await _run(ctx, scheduler, idle=lambda pid: pid != 1, extra_patches=[_trays(), *extra])
        return item_id

    @pytest.mark.asyncio
    async def test_claimed_in_this_pass(self, ctx):
        # A job pinned to X1C-2, ahead in the queue, goes out to it in this pass.
        pinned_id = await _add_item(ctx, printer_id=2, position=1)
        scheduler = PrintScheduler()
        item_id = await self._pass(ctx, scheduler)

        assert (await _get(ctx, pinned_id)).waiting_reason is None
        assert (await _get(ctx, item_id)).waiting_reason == self.REASON
        assert sorted(h.printer_id for h in scheduler.filament_holds_snapshot()[item_id]) == [3]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("held_by", ["plate", "door"])
    async def test_held_for_a_job_pinned_to_it(self, ctx, held_by):
        # The job pinned to X1C-2 is next there once the hold ends.
        pinned_id = await _add_item(ctx, printer_id=2, position=1)
        scheduler = PrintScheduler()
        module = "backend.app.services.print_scheduler"

        def idle(pid, *args, ignore_plate_clear=False, **kwargs):
            return pid == 3 or (pid == 2 and (held_by != "plate" or ignore_plate_clear))

        extra = [patch.object(scheduler, "_is_printer_idle", MagicMock(side_effect=idle))]
        if held_by == "door":
            extra.append(patch(f"{module}.ha_sensor_manager.blocked_printers", AsyncMock(return_value={2: "Door"})))
        item_id = await self._pass(ctx, scheduler, extra)

        assert (await _get(ctx, pinned_id)).waiting_reason
        assert (await _get(ctx, item_id)).waiting_reason == self.REASON
        assert sorted(h.printer_id for h in scheduler.filament_holds_snapshot()[item_id]) == [3]

    @pytest.mark.asyncio
    async def test_in_its_post_dispatch_hold_window(self, ctx):
        scheduler = PrintScheduler()
        scheduler._dispatch_holds[2] = (time.monotonic(), "IDLE", None)
        item_id = await self._pass(
            ctx,
            scheduler,
            [patch.object(scheduler, "_printer_in_dispatch_hold", MagicMock(side_effect={2}.__contains__))],
        )

        assert (await _get(ctx, item_id)).waiting_reason == self.REASON

    @pytest.mark.asyncio
    async def test_with_an_upload_in_flight(self, ctx):
        scheduler = PrintScheduler()
        task = MagicMock()
        task.done.return_value = False
        scheduler._inflight[999] = (task, 2)
        item_id = await self._pass(ctx, scheduler)

        assert (await _get(ctx, item_id)).waiting_reason == self.REASON


class TestStartsByItself:
    """Loaded filament first, with the colour on the busy X1C-1: the idle printers without it are
    named, but the job needs neither priority nor a printer kept free."""

    @pytest.mark.asyncio
    @pytest.mark.parametrize(("hours", "told"), [("48", 0), ("None", 1)])
    async def test_it_is_named_without_a_countdown(self, ctx, hours, told):
        await _mode(ctx, hours=hours)
        item_id = await _add_item(ctx, filament_overrides=json.dumps([RED]), waiting_reason="Busy: X1C-1", age_hours=49)
        scheduler = PrintScheduler()
        waiting = AsyncMock()

        for _ in range(2):
            await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: pid != 1, extra_patches=[_trays()])

        assert (await _get(ctx, item_id)).waiting_reason == f"{WAITING} | Busy: X1C-1"
        assert waiting.await_count == told
        assert sorted(h.printer_id for h in scheduler.filament_holds_snapshot()[item_id]) == [2, 3]

    @pytest.mark.asyncio
    @pytest.mark.parametrize("colour_on_busy", [True, False])
    async def test_only_a_job_no_printer_has_the_colour_for_keeps_one_free(self, ctx, colour_on_busy):
        # Both jobs are past the wait limit. The blue one behind it fits X1C-2, the
        # only idle printer: it waits only while the red job needs that one.
        await _mode(ctx)
        red = await _add_item(ctx, filament_overrides=json.dumps([RED]), position=1, age_hours=49)
        blue = {**RED, "color": "#0000FF", "color_name": "Blue"}
        behind = await _add_item(ctx, filament_overrides=json.dumps([blue]), position=2, age_hours=49)

        with patch.dict(LOADED, {} if colour_on_busy else {1: "0000FFFF"}):
            result = await _run(ctx, PrintScheduler(), idle=lambda pid: pid == 2, extra_patches=[_trays()])

        assert (await _get(ctx, red)).waiting_reason.endswith(_HAS_PRIORITY) is not colour_on_busy
        assert _dispatched(result) == ([behind] if colour_on_busy else [])

    @pytest.mark.asyncio
    async def test_a_busy_printer_too_short_for_the_job_keeps_the_countdown(self, ctx):
        # X1C-1 has the red but too little of it: the job does not start there by itself.
        await _mode(ctx)
        item_id = await _add_item(ctx, filament_overrides=json.dumps([RED]))
        await _run(ctx, PrintScheduler(), idle=lambda pid: pid != 1, short={1}, extra_patches=[_trays()])

        reason = (await _get(ctx, item_id)).waiting_reason
        assert "X1C-2 (needs PLA (Red))" in reason
        assert "priority in" in reason

    @pytest.mark.asyncio
    @pytest.mark.parametrize("colour_on_refused", [True, False])
    async def test_a_refused_printer_ends_the_countdown_only_with_the_colour(self, ctx, colour_on_refused):
        # X1C-1 refused an upload and is tried again by itself; the others stand idle without the red.
        await _mode(ctx)
        item_id = await _add_item(ctx, filament_overrides=json.dumps([RED]))
        scheduler = PrintScheduler()
        scheduler._upload_backoff[1] = time.monotonic() + 600

        with patch.dict(LOADED, {} if colour_on_refused else {1: "0000FFFF"}):
            await _run(ctx, scheduler, extra_patches=[_trays()])

        reason = (await _get(ctx, item_id)).waiting_reason
        assert reason.startswith(f"{WAITING} | {_refused_upload_hold_reason('X1C-1', None)}")
        assert ("priority in" in reason) is not colour_on_refused

    @pytest.mark.asyncio
    async def test_a_wait_for_something_else_is_told_with_a_maximum_wait(self, ctx):
        # No filament wait: every printer has the red but is off, with no plug to switch it on.
        await _mode(ctx)
        await _add_item(ctx, filament_overrides=json.dumps([RED]))
        waiting = AsyncMock()

        with patch.dict(LOADED, {2: "FF0000FF", 3: "FF0000FF"}):
            await _run(ctx, PrintScheduler(), waiting=waiting, connected=lambda pid: False, extra_patches=[_trays()])

        waiting.assert_awaited_once()
        assert waiting.await_args.kwargs["waiting_reason"].startswith("Offline, no Auto On smart plug: ")

    @pytest.mark.asyncio
    async def test_a_model_no_printer_has_the_colour_for_keeps_the_countdown(self, ctx):
        # X1C-1 has the red and prints, but the P1S version needs it loaded.
        await _mode(ctx)
        item_id = await _add_item(ctx, variants=["X1C", "P1S"], filament_overrides=json.dumps([RED]))
        async with ctx.session_maker() as db:
            await db.execute(update(PrintQueueVariant).values(filament_overrides=json.dumps([RED])))
            await db.commit()

        with patch.dict(LOADED, {4: "0000FFFF", 5: "0000FFFF"}):
            await _run(ctx, PrintScheduler(), idle=lambda pid: pid != 1, extra_patches=[_trays()])

        assert "priority in" in (await _get(ctx, item_id)).waiting_reason


class TestTakingTurns:
    """X1C-1 has the colour and prints all day. X1C-2 and X1C-3 lack it and take
    turns standing idle between their own jobs, with passes in which both print.
    The same colour is missing the whole time, so it is told once (again only
    after ``WAITING_RETELL_SECONDS``, which these passes stay inside)."""

    # Which of X1C-2 and X1C-3 is idle in each pass; None: both print.
    TURNS = (2, None, 3, None, 2, 3, None, 2)

    @pytest.mark.asyncio
    async def test_the_wait_is_told_once(self, ctx):
        await _set(ctx, "queue_loaded_filament_first", "false")
        item_id = await _add_item(ctx, filament_overrides=json.dumps([RED]))
        scheduler = PrintScheduler()
        waiting = AsyncMock()
        reasons = []

        for idle_one in self.TURNS:
            await _run(ctx, scheduler, waiting=waiting, idle=lambda pid, i=idle_one: pid == i, extra_patches=[_trays()])
            reasons.append((await _get(ctx, item_id)).waiting_reason)

        assert "Waiting for filament: X1C-2 (needs PLA (Red)) | Busy: X1C-1" in reasons
        assert "Waiting for filament: X1C-3 (needs PLA (Red)) | Busy: X1C-1" in reasons
        assert "Busy: X1C-1" in reasons
        assert waiting.await_count == 1, reasons

    @pytest.mark.asyncio
    async def test_no_stock_is_told_once(self, ctx):
        await _set(ctx, "queue_loaded_filament_first", "false")
        await _set(ctx, "filament_override_inventory", "true")
        item_id = await _add_item(ctx, filament_overrides=json.dumps([RED]))
        scheduler = PrintScheduler()
        waiting = AsyncMock()

        with patch(OUT_OF_STOCK, AsyncMock()) as out_of_stock:
            for idle_one in self.TURNS:
                await _run(
                    ctx,
                    scheduler,
                    waiting=waiting,
                    idle=lambda pid, i=idle_one: pid == i,
                    extra_patches=[_trays(), _no_stock()],
                )

        assert _NO_STOCK_SUFFIX in (await _get(ctx, item_id)).waiting_reason
        out_of_stock.assert_awaited_once()
        assert waiting.await_count == 1

    @pytest.mark.asyncio
    async def test_printers_lacking_different_things_tell_each_once(self, ctx):
        # The job needs red and green. X1C-1 has both, X1C-3 the green, X1C-2 neither.
        await _set(ctx, "queue_loaded_filament_first", "false")
        await _add_item(ctx, filament_overrides=json.dumps([RED, {**GREEN, "slot_id": 2}]))
        scheduler = PrintScheduler()
        waiting = AsyncMock()

        with patch.dict(LOADED, {1: ("FF0000FF", "00FF00FF"), 3: "00FF00FF"}):
            for idle_one in self.TURNS:
                await _run(
                    ctx, scheduler, waiting=waiting, idle=lambda pid, i=idle_one: pid == i, extra_patches=[_trays()]
                )

        told = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
        assert len(told) == 2, told

    @pytest.mark.asyncio
    async def test_a_cross_model_wait_is_told_once(self, ctx):
        # The job has a version for the P1S too, and both of those print with the red.
        await _set(ctx, "queue_loaded_filament_first", "false")
        await _add_item(ctx, variants=["X1C", "P1S"], filament_overrides=json.dumps([RED]))
        async with ctx.session_maker() as db:
            await db.execute(update(PrintQueueVariant).values(filament_overrides=json.dumps([RED])))
            await db.commit()
        scheduler = PrintScheduler()
        waiting = AsyncMock()

        with patch.dict(LOADED, {4: "FF0000FF", 5: "FF0000FF"}):
            for idle_one in self.TURNS:
                await _run(
                    ctx, scheduler, waiting=waiting, idle=lambda pid, i=idle_one: pid == i, extra_patches=[_trays()]
                )

        assert waiting.await_count == 1, waiting.await_args_list

    def test_the_ask_leaves_out_printer_names_and_busy_parts(self):
        two = "Waiting for filament: X1C-2 (needs PLA (Red)) | Busy: X1C-1"
        three = "Waiting for filament: X1C-3 (needs PLA (Red)) | Busy: X1C-1, X1C-2"
        both = "Waiting for filament: X1C-3 (needs PLA (Red)); X1C-2 (needs PLA (Red))"
        assert _what_wait_asks(two) == _what_wait_asks(three) == _what_wait_asks(both)
        assert _what_wait_asks(two) != _what_wait_asks(two.replace("Red", "Blue"))
        assert _what_wait_asks(two) != _what_wait_asks(f"{two} | Offline, no Auto On smart plug: X1C-4")
        assert _what_wait_asks(f"{two} · priority in 3 h") == _what_wait_asks(f"{three} · has priority")
        # Farm reads every reason this way (no None for other ones): the rest is kept as it is.
        assert _what_wait_asks("Offline, no Auto On smart plug: X1C-1") == "Offline, no Auto On smart plug: X1C-1"


@pytest.mark.asyncio
async def test_a_printer_going_off_next_to_a_refused_upload_is_told(ctx):
    # Every printer has the red. X1C-1 refused an upload and the others print, then X1C-3 goes off.
    await _mode(ctx)
    item_id = await _add_item(ctx, filament_overrides=json.dumps([RED]))
    scheduler = PrintScheduler()
    scheduler._upload_backoff[1] = time.monotonic() + 600
    waiting = AsyncMock()

    with patch.dict(LOADED, {2: "FF0000FF", 3: "FF0000FF"}):
        for connected in (lambda pid: True, lambda pid: pid != 3):
            await _run(
                ctx,
                scheduler,
                waiting=waiting,
                idle=lambda pid: False,
                connected=connected,
                extra_patches=[_trays()],
            )
            if connected(3):
                waiting.assert_not_awaited()
                assert _refused_upload_hold_reason("X1C-1", None) in (await _get(ctx, item_id)).waiting_reason

    waiting.assert_awaited_once()
    assert "Offline, no Auto On smart plug: X1C-3" in waiting.await_args.kwargs["waiting_reason"]
