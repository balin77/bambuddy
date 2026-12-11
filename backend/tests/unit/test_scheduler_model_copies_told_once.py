"""Copies of an "Any <model>" job waiting for the same non-filament thing are told once."""

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)


def _reasons(result):
    return [c.kwargs["waiting_reason"] for c in result.waiting.await_args_list]


@pytest.mark.asyncio
@pytest.mark.parametrize("on", [False, True])
async def test_any_model_copies_all_printers_offline_told_once(ctx, on):
    """Five "Any X1C" copies; every X1C is offline (no plug): one printer to switch on."""
    await _mode(ctx, on=on, hours=None)
    for n in range(1, 6):
        await _add_item(ctx, position=n)
    scheduler = PrintScheduler()
    r = await _run(ctx, scheduler, connected=lambda pid: pid not in {1, 2, 3})
    assert len(_reasons(r)) <= 1, _reasons(r)


from unittest.mock import MagicMock, patch  # noqa: E402

from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _set  # noqa: E402


@pytest.mark.asyncio
async def test_any_model_copies_all_printers_await_plate_told_once(ctx):
    """Five "Any X1C" copies; every X1C waits for its plate: one round of plates to clear."""
    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    for n in range(1, 6):
        await _add_item(ctx, position=n)
    scheduler = PrintScheduler()
    plate = patch(
        "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
        MagicMock(side_effect=lambda pid: pid in {1, 2, 3}),
    )
    r = await _run(ctx, scheduler, extra_patches=(plate,))
    assert len(_reasons(r)) <= 1, _reasons(r)


@pytest.mark.asyncio
async def test_pinned_copies_await_plate_told_once(ctx):
    """Control: five copies pinned to X1C-1 waiting for its plate."""
    await _mode(ctx, on=False, hours=None)
    await _set(ctx, "require_plate_clear", "true")
    for n in range(1, 6):
        await _add_item(ctx, position=n, printer_id=1)
    scheduler = PrintScheduler()
    plate = patch(
        "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
        MagicMock(side_effect=lambda pid: pid in {1, 2, 3}),
    )
    r = await _run(ctx, scheduler, extra_patches=(plate,))
    assert len(_reasons(r)) <= 1, _reasons(r)
