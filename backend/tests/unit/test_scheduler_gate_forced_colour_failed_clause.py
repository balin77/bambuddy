"""A forced-colour model job keeps the "Last print failed:" clause.

X1C-1's last print failed (passed over before the matcher), X1C-2 and X1C-3
are idle but lack the forced colour. The reason names the colour to load and
the failed printer, so the Queue page offers Resume for it.
"""

from unittest.mock import MagicMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import ctx  # noqa: F401


@pytest.mark.asyncio
async def test_forced_colour_reason_keeps_the_failed_printer(ctx):  # noqa: F811
    scheduler = PrintScheduler()

    def missing_slots(pid, overrides, raw=None, **_kwargs):
        return [("PLA (Red)", overrides[0])] if pid in (2, 3) else []

    with (
        patch("backend.app.services.print_scheduler.printer_manager.is_connected", MagicMock(return_value=True)),
        patch.object(scheduler, "_is_printer_idle", MagicMock(return_value=True)),
        patch.object(scheduler, "_missing_force_color_pairs", MagicMock(side_effect=missing_slots)),
    ):
        async with ctx.session_maker() as db:
            printer_id, reason = await scheduler._find_idle_printer_for_model(
                db,
                "X1C",
                set(),
                filament_overrides=[{"slot_id": 1, "type": "PLA", "color": "#FF0000", "force_color_match": True}],
                failed_last={1},
            )
    assert printer_id is None
    assert "Last print failed: X1C-1" in (reason or ""), reason
