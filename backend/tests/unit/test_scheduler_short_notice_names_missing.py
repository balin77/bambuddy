"""The short-spool notice of a pinned job also names a filament not loaded at all.

It stands for the job's filament wait, whose own start notice it replaces, so
the filament with no tray must not go untold.
"""

from unittest.mock import AsyncMock

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)

pytestmark = pytest.mark.asyncio


async def test_missing_filament_named_in_some_notification(ctx):
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    for _ in range(3):
        await _run(ctx, scheduler, waiting=waiting, deficit_items={item_id}, unmatched_items={item_id})
    reason = (await _get(ctx, item_id)).waiting_reason
    assert "Earth Brown" in reason, reason
    told = [str(c.kwargs.get("waiting_reason")) + repr(c.kwargs.get("filaments")) for c in waiting.await_args_list]
    assert told, "nothing told at all"
    assert any("Earth Brown" in t for t in told), (
        f"the filament that is not loaded is never told; notifications: {told}"
    )
