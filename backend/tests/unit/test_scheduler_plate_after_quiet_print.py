"""A new plate after a print the job waited through quietly and an offline drop is told."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)


def _plate(on):
    return patch(
        "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
        MagicMock(side_effect=lambda pid: on and pid == 1),
    )


@pytest.mark.asyncio
async def test_new_plate_after_quiet_print_and_offline_is_told(ctx):
    await _mode(ctx, on=True, hours=None)
    from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _set

    await _set(ctx, "require_plate_clear", "true")
    item_id = await _add_item(ctx, printer_id=1, ams_mapping="[0]")
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    busy = lambda pid: pid != 1  # noqa: E731
    # 1. First plate: told.
    await _run(ctx, scheduler, waiting=waiting, idle=busy, deficit_items={item_id}, extra_patches=(_plate(True),))
    # 2. Plate cleared, another job prints there: this job reads its short spool next to Busy (quiet).
    await _run(ctx, scheduler, waiting=waiting, idle=busy, deficit_items={item_id}, extra_patches=(_plate(False),))
    assert "Busy" in ((await _get(ctx, item_id)).waiting_reason or "")
    # 3. The print ends while the printer is offline.
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid != 1, deficit_items={item_id})
    # 4. Back, with the new plate that print left.
    await _run(ctx, scheduler, waiting=waiting, idle=busy, deficit_items={item_id}, extra_patches=(_plate(True),))
    assert (await _get(ctx, item_id)).waiting_reason.startswith("Waiting for plate")
    reasons = [c.kwargs["waiting_reason"] for c in waiting.await_args_list]
    plate_told = [r for r in reasons if r.startswith("Waiting for plate")]
    assert len(plate_told) == 2, reasons
