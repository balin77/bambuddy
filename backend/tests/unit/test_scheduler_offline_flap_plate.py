"""A printer waiting for its plate that drops offline and comes back does not repeat the plate notice."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    _set,
    ctx,
)


def _reasons(waiting):
    return [c.kwargs["waiting_reason"] for c in waiting.await_args_list]


@pytest.mark.asyncio
@pytest.mark.parametrize("copies", [1, 3])
async def test_plate_offline_flap_tells_plate_once(ctx, copies):
    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    ids = [await _add_item(ctx, printer_id=1, position=i + 1) for i in range(copies)]
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    plate = lambda: patch(  # noqa: E731
        "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
        MagicMock(side_effect=lambda pid: pid == 1),
    )
    off = lambda pid: pid != 1  # noqa: E731
    # Plate wait, then three short Wi-Fi drops of the same printer.
    await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: pid != 1, extra_patches=(plate(),))
    for _ in range(3):
        await _run(ctx, scheduler, connected=off, waiting=waiting)
        await _run(ctx, scheduler, waiting=waiting, idle=lambda pid: pid != 1, extra_patches=(plate(),))
    rows = [(await _get(ctx, i)).waiting_reason for i in ids]
    assert all((r or "").startswith("Waiting for plate") for r in rows), rows
    reasons = _reasons(waiting)
    plate_told = [r for r in reasons if "plate" in r.lower()]
    assert len(plate_told) == 1, reasons
