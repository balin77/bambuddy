"""A Load entry never offers the backup spool of the running print as a place to load (#3640)."""

import pytest

from backend.tests.unit.test_slot_hints_3634 import (
    BLUE,
    GREEN,
    RED,
    WHITE,
    _hints,
    _holds,
    _job,
    _loaded_ams,
    _need,
    _scheduler_with,
    _status,
)


async def _offered(backup):
    # Tray 0 prints; tray 2 holds the same red: the firmware's backup for it.
    running = _status(
        _loaded_ams(RED, BLUE, RED, WHITE),
        state="RUNNING",
        print_ams_mapping=[0],
        tray_now=0,
        ams_filament_backup=backup,
    )
    scheduler = _scheduler_with({1: _need(GREEN)})
    hints = await _hints(scheduler, {1: running}, [_job(1)], _holds(1))
    return [s.tray_id for s in hints[1].slots]


@pytest.mark.asyncio
async def test_the_backup_peer_of_the_running_tray_is_not_offered():
    assert await _offered(True) == [1, 3]


@pytest.mark.asyncio
async def test_with_backup_off_the_peer_is_offered_again():
    assert await _offered(False) == [1, 2, 3]
