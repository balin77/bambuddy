"""A pinned job's short spool stays in the To do list while its printer awaits plate confirmation.

While the printer prints, the short spool is recorded next to "Busy". Once the
print ends and the plate waits for confirmation, the reason reads "Waiting for
plate confirmation", and the spool must stay recorded: the person clearing the
plate can swap it at the same visit, as for an "Any <model>" job.
"""

from unittest.mock import patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_busy_short_spool import _deficit_for, _mapping
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _get,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)


@pytest.mark.asyncio
async def test_pinned_short_hold_survives_the_plate_gate(ctx):
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1)
    scheduler = PrintScheduler()

    # Printing: the short spool is recorded.
    await _run(ctx, scheduler, idle=lambda pid: False, extra_patches=[_deficit_for({item_id}), _mapping()])
    assert scheduler.filament_holds_snapshot().get(item_id)

    # Print over, plate not yet confirmed: same spool, same job.
    await _run(
        ctx,
        scheduler,
        idle=lambda pid: False,
        extra_patches=[
            _deficit_for({item_id}),
            _mapping(),
            patch("backend.app.services.print_scheduler._plate_clear_holds", lambda pid, req: True),
        ],
    )
    reason = (await _get(ctx, item_id)).waiting_reason
    assert reason.startswith("Waiting for plate confirmation"), reason
    assert scheduler.filament_holds_snapshot().get(item_id), (
        "short spool dropped from the To do list while the plate waits for confirmation"
    )
