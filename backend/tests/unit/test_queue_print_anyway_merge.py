"""Print anyway's merge on a slot the fresh match leaves empty.

Stored [0, 5], tray 0 now rejected by the fit check, slot 1's filament matched
nowhere (fresh match [-1, 5]). The merge gives back the stored mapping, so
mapping_for_print_anyway returns None and dispatch keeps [0, 5] unchecked, as
upstream's Print anyway does for a missing filament.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pytest

from backend.app.services.print_scheduler import scheduler

pytestmark = pytest.mark.asyncio


async def test_merge_with_only_the_conflicting_slot_unmatched_keeps_stored():
    item = SimpleNamespace(id=1, ams_mapping=json.dumps([0, 5]))
    with (
        patch("backend.app.services.print_scheduler.printer_manager.is_connected", return_value=True),
        patch.object(scheduler, "_stored_mapping_conflict", AsyncMock(return_value="tray 0 holds PETG")),
        patch.object(scheduler, "_compute_ams_mapping_for_printer", AsyncMock(return_value=[-1, 5])),
    ):
        assert await scheduler.mapping_for_print_anyway(None, item, 1) is None
