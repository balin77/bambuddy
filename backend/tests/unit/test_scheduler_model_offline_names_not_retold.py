"""An "Any <model>" job told "Offline" is not told again as each printer comes back busy.

8e27b2374 tells a model job's reason when the previous one was told and the
new one was not. A model job's offline reason names the offline printers, so
each printer that comes back and prints changes the text: every such pass
sends a new Queue Job Waiting that asks nothing new (the rest are still off).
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


def _reasons(waiting):
    return [c.kwargs["waiting_reason"] for c in waiting.await_args_list]


@pytest.mark.asyncio
async def test_printers_coming_back_busy_one_by_one_do_not_retell_offline(ctx):
    await _mode(ctx, on=False, hours=None)
    job = await _add_item(ctx)  # Any X1C (printers 1, 2, 3)
    scheduler = PrintScheduler()
    waiting = AsyncMock()
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: False)
    first = (await _get(ctx, job)).waiting_reason
    assert first.startswith("Offline"), first
    assert len(_reasons(waiting)) == 1

    # Printer 1 comes back and prints; 2 and 3 stay off.
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid == 1, idle=lambda pid: False)
    second = (await _get(ctx, job)).waiting_reason
    # Printer 2 comes back and prints too; 3 stays off.
    await _run(ctx, scheduler, waiting=waiting, connected=lambda pid: pid in (1, 2), idle=lambda pid: False)
    third = (await _get(ctx, job)).waiting_reason
    assert first != second != third, (first, second, third)
    assert len(_reasons(waiting)) == 1, (
        f"nothing new was asked (the same printers are still to be switched on), told {_reasons(waiting)}"
    )


def test_a_refused_upload_is_no_request_of_its_own():
    """A printer refusing an upload sent its own notice: another one asks nothing new."""
    from backend.app.services.print_scheduler import _REFUSED_UPLOAD_TAIL, _wait_ask_kinds

    one = f"Offline: X1C-1 | X1C-2 is not accepting files — {_REFUSED_UPLOAD_TAIL}"
    two = f"Offline: X1C-1 | X1C-2 is not accepting files — {_REFUSED_UPLOAD_TAIL} | X1C-3 is not accepting files — {_REFUSED_UPLOAD_TAIL}"
    assert _wait_ask_kinds(two) <= _wait_ask_kinds(one)
