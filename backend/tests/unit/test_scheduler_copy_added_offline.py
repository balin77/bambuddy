"""A copy added while the printer is offline does not tell its plate again when it returns."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _mode,
    _run,
    _set,
    ctx,
)


def _plate():
    return patch(
        "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
        MagicMock(side_effect=lambda pid: pid == 1),
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("position", [0, 5])
async def test_copy_added_during_offline_does_not_retell_plate(ctx, position):
    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    await _add_item(ctx, printer_id=1, position=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    busy = lambda pid: pid != 1  # noqa: E731
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(),))
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid != 1)
    await _add_item(ctx, printer_id=1, position=position)  # a copy, in front or behind
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid != 1)
    await _run(ctx, scheduler, waiting=waiting, idle=busy, extra_patches=(_plate(),))
    reasons = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    assert len([r for r in reasons if r.startswith("Waiting for plate")]) == 1, reasons
