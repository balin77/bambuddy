"""Print anyway's merged mapping never gives two plate slots one tray.

Stored [0, 1] (Red PLA in tray 0, Blue PETG in tray 1). Since then tray 0 was
emptied and Red moved to tray 1; Blue is gone. The fresh match is [1, -1];
the stored tray 1 is not kept for slot 2, which the fresh match gave slot 1
(the matcher and ``_fill_unresolved_slots`` never give two slots one tray).
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler


@pytest.mark.asyncio
async def test_print_anyway_merge_does_not_reuse_a_tray():
    scheduler = PrintScheduler()
    scheduler._planned_mapping = AsyncMock(return_value=[1, -1])
    item = MagicMock(id=5, ams_mapping="[0, 1]", printer_id=3)
    with patch("backend.app.services.print_scheduler.printer_manager.is_connected", return_value=True):
        merged = await scheduler.mapping_for_print_anyway(AsyncMock(), item, 3)
    assert merged is not None
    used = [t for t in merged if t >= 0]
    assert len(used) == len(set(used)), f"two slots share a tray: {merged}"
