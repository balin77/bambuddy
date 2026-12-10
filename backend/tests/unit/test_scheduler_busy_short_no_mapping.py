"""A pinned job with no stored AMS mapping on a busy printer, short on its one spool.

The busy hold runs before the mapping is stored, so the mapping the job would
get there is worked out: the short spool is not also named as not loaded.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.app.services.queue_todo import TodoJob, build_todo
from backend.tests.unit.test_scheduler_busy_short_spool import _deficit_for, _mapping
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    ctx,
)

pytestmark = pytest.mark.asyncio

_REQ = [{"slot_id": 1, "type": "PLA", "color": "#FFFFFF", "used_grams": 120.0}]


async def test_busy_short_without_stored_mapping_is_short_only(ctx):
    await _mode(ctx)
    item_id = await _add_item(ctx, printer_id=1)  # no ams_mapping stored
    assert (await _get(ctx, item_id)).ams_mapping is None
    scheduler = PrintScheduler()
    status = SimpleNamespace(raw_data={}, state="RUNNING")
    await _run(
        ctx,
        scheduler,
        idle=lambda pid: False,
        real_unmatched=True,
        extra_patches=[
            _deficit_for({item_id}),
            _mapping(),  # the matcher maps slot 1 to tray 3: the PLA is loaded
            patch.object(scheduler, "_get_filament_requirements", AsyncMock(return_value=[dict(r) for r in _REQ])),
            patch.object(scheduler, "_build_loaded_filaments", MagicMock(return_value=[{"x": 1}])),
            patch("backend.app.services.print_scheduler.printer_manager.get_status", MagicMock(return_value=status)),
        ],
    )
    reason = (await _get(ctx, item_id)).waiting_reason
    (hold,) = scheduler.filament_holds_snapshot()[item_id]
    assert all(f.short for f in hold.filaments), (
        f"loaded-but-short PLA also listed as not loaded: {hold.filaments!r}; reason {reason!r}"
    )
    job = TodoJob(item_id, "job", frozenset({1}), 1, None, None, False, True)
    out = build_todo([job], {1: "X1C-1"}, scheduler.filament_holds_snapshot(), [1], {}, [], idle_printers=set())
    assert out is not None
