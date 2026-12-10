"""Two jobs short on the same spool, the second also lacking a filament: the missing one is told."""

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


async def test_second_job_missing_filament_is_told(ctx):
    await _mode(ctx)
    a = await _add_item(ctx, printer_id=1, position=1)
    b = await _add_item(ctx, printer_id=1, position=2)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    for _ in range(3):
        await _run(ctx, scheduler, waiting=waiting, deficit_items={a, b}, unmatched_items={b})
    assert "Earth Brown" in (await _get(ctx, b)).waiting_reason
    told = [str(c.kwargs.get("waiting_reason")) for c in waiting.await_args_list]
    assert any("Earth Brown" in t for t in told), told
