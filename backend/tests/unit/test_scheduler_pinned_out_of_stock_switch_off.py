"""Out of Stock of a pinned job is told once over print and switch-off cycles.

The idle path names the forced colour "PLA Lava Red", the switched-off path
"PLA (Lava Red)": the same shortage either way.
"""

import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.inventory_stock import StockEntry
from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit import test_scheduler_loaded_filament_first_3587 as ff
from backend.tests.unit.test_pinned_inventory_filament_3649 import NOTIFY, PICK, STOCK
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import ctx  # noqa: F401 - fixture

READING = {"ams": [{"tray": [{"tray_type": "PLA", "tray_color": "00FF00FF", "tray_info_idx": "GFA00"}]}]}


async def _phase(ctx, scheduler, notify, phase):
    entries = [StockEntry("PLA", "#C0392B", "GFA00", "", "", None, None, None, 0, 0.0)]
    plug = MagicMock(id=1, name="plug", auto_on=True, enabled=True, printer_id=1, controls_printer_power=True)
    extra = [
        patch(STOCK, AsyncMock(return_value=entries)),
        patch(NOTIFY, notify),
        patch.object(scheduler, "_get_smart_plugs", AsyncMock(return_value=[plug])),
        patch.object(scheduler, "_power_on_and_wait", AsyncMock(return_value=False)),
        patch.object(scheduler, "_tray_reading", MagicMock(return_value=READING)),
        patch(
            "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
            MagicMock(return_value=phase == "plate"),
        ),
    ]
    await ff._run(
        ctx,
        scheduler,
        real_unmatched=True,
        connected=lambda pid: not (pid == 1 and phase == "off"),
        idle=lambda pid: phase == "idle",
        extra_patches=extra,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("between", ["busy", "plate"])
async def test_out_of_stock_told_once_over_print_and_switch_off_cycles(ctx, between):
    await ff._mode(ctx, hours="None")
    await ff._set(ctx, "filament_override_inventory", "true")
    await ff._set(ctx, "require_plate_clear", "true")
    item_id = await ff._add_item(ctx, printer_id=1, filament_overrides=json.dumps([PICK]), ams_mapping=json.dumps([-1]))
    scheduler = PrintScheduler()
    notify = AsyncMock()
    reasons = []
    # Three days: idle (told), another job prints, auto-off switches it off overnight.
    for _day in range(3):
        for phase in ("idle", between, "off"):
            await _phase(ctx, scheduler, notify, phase)
            reasons.append((phase, (await ff._get(ctx, item_id)).waiting_reason))
    told = [c.kwargs["filament"] for c in notify.await_args_list]
    assert len(told) == 1, f"{told}\n" + "\n".join(map(str, reasons))


@pytest.mark.asyncio
async def test_idle_event_once_from_idle_into_switched_off(ctx):
    """Explore: the printer stands idle (told after 5 min), then auto-off switches it off."""
    from datetime import datetime, timedelta, timezone

    await ff._mode(ctx, hours="None")
    await ff._set(ctx, "filament_override_inventory", "true")
    await ff._add_item(ctx, printer_id=1, filament_overrides=json.dumps([PICK]), ams_mapping=json.dumps([-1]))
    scheduler = PrintScheduler()
    now = [datetime(2026, 12, 1, tzinfo=timezone.utc)]
    scheduler._idle_watch.clock = lambda: now[0]
    idle_told = AsyncMock()
    entries = [StockEntry("PLA", "#C0392B", "GFA00", "", "", None, None, None, 0, 0.0)]
    plug = MagicMock(
        id=1, name="plug", auto_on=True, enabled=True, printer_id=1, controls_printer_power=True, last_state="OFF"
    )
    log = []
    for phase, passes in (("idle", 14), ("off", 30), ("idle", 14), ("off", 14)):
        for _ in range(passes):
            now[0] += timedelta(seconds=30)
            before = idle_told.await_count
            await ff._run(
                ctx,
                scheduler,
                real_unmatched=True,
                connected=lambda pid, phase=phase: not (pid == 1 and phase == "off"),
                idle=lambda pid: True,
                extra_patches=[
                    patch(STOCK, AsyncMock(return_value=entries)),
                    patch(NOTIFY, AsyncMock()),
                    patch.object(scheduler, "_get_smart_plugs", AsyncMock(return_value=[plug])),
                    patch.object(scheduler, "_wakeable_printer_ids", AsyncMock(return_value={1})),
                    patch.object(scheduler, "_power_on_and_wait", AsyncMock(return_value=False)),
                    patch.object(scheduler, "_tray_reading", MagicMock(return_value=READING)),
                    patch(
                        "backend.app.services.notification_service.notification_service.on_printer_idle_for_filament",
                        idle_told,
                    ),
                ],
            )
            if idle_told.await_count > before:
                log.append((phase, now[0], [n.line for j in idle_told.await_args.args[2] for n in j.needs]))
    assert len(log) == 1, "\n".join(map(str, log))
