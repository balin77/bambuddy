"""A busy printer with a job's forced colour does not hide an idle one without it.

A model job with a forced colour waited on "Busy: A1 Links" alone when A1 Links
was printing with the colour loaded and A1 rechts stood idle without it: the
idle printer was in neither the reason nor the filament holds, so the "To do"
list had nothing to load on it. The idle printer is named next to the busy one
now, and its hold feeds the "To do" list. A printer printing without the colour
stays out, as before. A filament the inventory has no spool of is flagged, never
a reason to leave the entry out.
"""

import json
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import update

from backend.app.models.printer import Printer
from backend.app.services.inventory_stock import StockEntry
from backend.app.services.notification_content import NotificationFilament
from backend.app.services.print_scheduler import _NO_STOCK_SUFFIX, PrintScheduler
from backend.app.services.queue_todo import KIND_LOAD_FILAMENT, TodoFilament, TodoJob, build_todo
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _get,
    _mode,
    _run,
    _set,
    ctx,  # noqa: F401 - fixture
)

RED = {"slot_id": 1, "type": "PLA", "color": "#FF0000", "color_name": "Red", "force_color_match": True}
RED_TODO = TodoFilament("PLA", "#FF0000", "Red")
ENTRIES = "backend.app.services.print_scheduler.PrintScheduler._stock_entries"
OUT_OF_STOCK = "backend.app.services.notification_service.notification_service.on_filament_out_of_stock"

# X1C-1 has the red, X1C-2 and X1C-3 blue.
LOADED = {1: "FF0000FF", 2: "0000FFFF", 3: "0000FFFF"}


def _status(pid):
    tray = {"id": 0, "tray_type": "PLA", "tray_color": LOADED.get(pid, "FFFFFFFF")}
    return SimpleNamespace(raw_data={"ams": [{"id": 0, "tray": [tray]}]}, state="IDLE")


def _trays():
    return patch("backend.app.services.print_scheduler.printer_manager.get_status", MagicMock(side_effect=_status))


def _no_stock():
    return patch(ENTRIES, AsyncMock(return_value=[StockEntry("PLA", "#FF0000", "", "", "", None, None, None, 0, 0.0)]))


class TestMatcher:
    async def _find(self, ctx, *, idle, exclude=frozenset(), scheduler=None, extra=(), about_to_print=None):
        scheduler = scheduler or PrintScheduler()
        holds: dict[int, list[TodoFilament]] = {}
        notice: dict[int, list[NotificationFilament]] = {}
        out_of_stock: list[str] = []
        with ExitStack() as stack:
            stack.enter_context(
                patch("backend.app.services.print_scheduler.printer_manager.is_connected", MagicMock(return_value=True))
            )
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
                    missing_filaments=notice,
                    out_of_stock=out_of_stock,
                    about_to_print=about_to_print,
                )
        return result, holds, notice, out_of_stock

    @pytest.mark.asyncio
    async def test_the_idle_printers_without_the_colour_are_named_next_to_the_busy_one(self, ctx):
        (printer_id, reason), holds, notice, _ = await self._find(ctx, idle=lambda pid: pid != 1)

        assert printer_id is None
        assert reason == "Waiting for filament: X1C-2 (needs PLA (Red)); X1C-3 (needs PLA (Red)) | Busy: X1C-1"
        assert holds == {2: [RED_TODO], 3: [RED_TODO]}
        red = NotificationFilament(type="PLA", color_hex="#FF0000", color_name="Red")
        assert notice == {2: [red], 3: [red]}

    @pytest.mark.asyncio
    async def test_a_printer_busy_in_this_pass_counts_as_busy(self, ctx):
        (printer_id, reason), holds, _, _ = await self._find(ctx, idle=lambda pid: True, exclude={1})

        assert printer_id is None
        assert reason == "Waiting for filament: X1C-2 (needs PLA (Red)); X1C-3 (needs PLA (Red)) | Busy: X1C-1"
        assert holds == {2: [RED_TODO], 3: [RED_TODO]}

    @pytest.mark.asyncio
    async def test_a_printer_printing_without_the_colour_stays_out(self, ctx):
        # X1C-2 prints with blue: loading red there means stopping a print, so it is not named.
        (_, reason), holds, notice, _ = await self._find(ctx, idle=lambda pid: pid == 3)

        assert reason == "Waiting for filament: X1C-3 (needs PLA (Red)) | Busy: X1C-1"
        assert set(holds) == {3}
        assert set(notice) == {3}

    @pytest.mark.asyncio
    async def test_an_idle_printer_held_back_by_something_else_is_named_too(self, ctx):
        # X1C-2 is claimed (or interlocked, drying, behind the plate gate) yet idle and lacks the colour.
        (_, reason), holds, notice, _ = await self._find(ctx, idle=lambda pid: pid != 1, exclude={1, 2})

        assert reason == "Waiting for filament: X1C-2 (needs PLA (Red)); X1C-3 (needs PLA (Red)) | Busy: X1C-1"
        assert set(holds) == {2, 3}
        assert set(notice) == {2, 3}

    @pytest.mark.asyncio
    async def test_a_printer_about_to_print_is_not_named(self, ctx):
        # X1C-2 is claimed for dispatch (or in its hold window, or has an upload in
        # flight): its state still reads idle, but no colour is asked for there.
        (_, reason), holds, notice, _ = await self._find(
            ctx, idle=lambda pid: pid != 1, exclude={1, 2}, about_to_print={2}
        )

        assert reason == "Waiting for filament: X1C-3 (needs PLA (Red)) | Busy: X1C-1"
        assert set(holds) == {3}
        assert set(notice) == {3}

    @pytest.mark.asyncio
    async def test_a_name_two_printers_share_names_only_the_idle_one(self, ctx):
        async with ctx.session_maker() as db:
            await db.execute(update(Printer).where(Printer.id.in_((2, 3))).values(name="Twin"))
            await db.commit()
        # Twin 2 prints without the colour and stays out; Twin 3 is idle.
        (_, reason), holds, _, _ = await self._find(ctx, idle=lambda pid: pid == 3)

        assert reason == "Waiting for filament: Twin (needs PLA (Red)) | Busy: X1C-1"
        assert set(holds) == {3}

    @pytest.mark.asyncio
    async def test_only_busy_printers_read_busy_as_before(self, ctx):
        (_, reason), holds, notice, _ = await self._find(ctx, idle=lambda pid: False)

        assert reason == "Busy: X1C-1"
        assert holds == {}
        assert notice == {}

    @pytest.mark.asyncio
    async def test_no_stock_is_flagged_and_the_hold_stays(self, ctx):
        scheduler = PrintScheduler()
        scheduler._inventory_hints = True
        (_, reason), holds, _, out_of_stock = await self._find(
            ctx, idle=lambda pid: pid != 1, scheduler=scheduler, extra=(_no_stock(),)
        )

        assert reason == (
            f"Waiting for filament: X1C-2 (needs PLA (Red){_NO_STOCK_SUFFIX}); "
            f"X1C-3 (needs PLA (Red){_NO_STOCK_SUFFIX}) | Busy: X1C-1"
        )
        flagged = TodoFilament("PLA", "#FF0000", "Red", no_stock=True)
        assert holds == {2: [flagged], 3: [flagged]}
        assert out_of_stock == ["PLA (Red)"]


def _todo(scheduler, item_id):
    job = TodoJob(item_id, "job", frozenset({1, 2, 3}), None, "x1c", "X1C", False)
    return build_todo(
        [job],
        {1: "X1C-1", 2: "X1C-2", 3: "X1C-3"},
        scheduler.filament_holds_snapshot(),
        [],
        {},
        [],
        idle_printers={2, 3},
    )


def _load_entries(todo):
    return [entry for group in todo["groups"] for entry in group["entries"] if entry["kind"] == KIND_LOAD_FILAMENT]


class TestQueuePass:
    @pytest.mark.asyncio
    async def test_the_to_do_list_gets_a_load_entry_for_the_idle_printer(self, ctx):
        item_id = await _add_item(ctx, filament_overrides=json.dumps([RED]), waiting_reason="Busy: X1C-1")
        scheduler = PrintScheduler()
        waiting = AsyncMock()

        await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: pid != 1, extra_patches=[_trays()])

        reason = (await _get(ctx, item_id)).waiting_reason
        assert reason == "Waiting for filament: X1C-2 (needs PLA (Red)); X1C-3 (needs PLA (Red)) | Busy: X1C-1"
        assert sorted(h.printer_id for h in scheduler.filament_holds_snapshot()[item_id]) == [2, 3]
        (entry,) = _load_entries(_todo(scheduler, item_id))
        assert {p["id"] for p in entry["printers"]} <= {2, 3}
        assert entry["printers"]
        assert [(f["type"], f["color"]) for f in entry["filaments"]] == [("PLA", "#FF0000")]

        # Told once, when the job stopped waiting only for a busy printer.
        waiting.assert_awaited_once()
        assert waiting.await_args.kwargs["waiting_reason"] == reason

        # The same state on the next passes says nothing again.
        for _ in range(2):
            await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: pid != 1, extra_patches=[_trays()])
        waiting.assert_awaited_once()
        assert (await _get(ctx, item_id)).waiting_reason == reason

    @pytest.mark.asyncio
    async def test_loaded_filament_first_names_the_wait_without_priority(self, ctx):
        # Past the wait limit, but X1C-1 has the red: the job starts there by itself,
        # so it gains no priority, the one moment a filament wait is told.
        await _mode(ctx)
        item_id = await _add_item(ctx, filament_overrides=json.dumps([RED]), waiting_reason="Busy: X1C-1", age_hours=49)
        scheduler = PrintScheduler()
        waiting = AsyncMock()

        for _ in range(3):
            await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: pid != 1, extra_patches=[_trays()])

        reason = (await _get(ctx, item_id)).waiting_reason
        assert reason == "Waiting for filament: X1C-2 (needs PLA (Red)); X1C-3 (needs PLA (Red)) | Busy: X1C-1"
        waiting.assert_not_awaited()
        assert _load_entries(_todo(scheduler, item_id))

    @pytest.mark.asyncio
    async def test_a_filament_with_no_stock_keeps_its_load_entry(self, ctx):
        await _set(ctx, "filament_override_inventory", "true")
        item_id = await _add_item(ctx, filament_overrides=json.dumps([RED]))
        scheduler = PrintScheduler()

        with patch(OUT_OF_STOCK, AsyncMock()) as out_of_stock:
            for _ in range(2):
                await _run(ctx, scheduler, idle=lambda pid: pid != 1, extra_patches=[_trays(), _no_stock()])

        assert _NO_STOCK_SUFFIX in (await _get(ctx, item_id)).waiting_reason
        out_of_stock.assert_awaited_once()
        (entry,) = _load_entries(_todo(scheduler, item_id))
        assert entry["printers"]
        assert [(f["type"], f["color"], f["no_stock"]) for f in entry["filaments"]] == [("PLA", "#FF0000", True)]
