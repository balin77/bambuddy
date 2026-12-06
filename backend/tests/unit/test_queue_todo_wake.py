"""A user action wakes the scheduler loop instead of waiting out the interval (#3615)."""

import asyncio
import time
from unittest.mock import MagicMock, patch

import pytest

from backend.app.services.print_scheduler import PrintScheduler


async def _run_loop(scheduler: PrintScheduler, passes: list[float], seconds: float, wake_after: float | None):
    async def check_queue():
        passes.append(time.monotonic())
        return False

    scheduler.check_queue = check_queue
    scheduler._sample_chamber_temps = MagicMock()

    async def noop():
        return None

    scheduler._clear_stale_dispatch_claims = lambda at_startup=False: noop()
    scheduler._close_stranded_printing_items = noop
    task = asyncio.create_task(scheduler.run())
    if wake_after is not None:
        await asyncio.sleep(wake_after)
        scheduler.wake()
    await asyncio.sleep(seconds)
    scheduler._running = False
    scheduler.wake()
    await asyncio.wait_for(task, 2)


@pytest.mark.asyncio
async def test_wake_runs_a_pass_well_before_the_interval():
    scheduler = PrintScheduler()
    scheduler._check_interval = 30
    passes: list[float] = []
    started = time.monotonic()
    await _run_loop(scheduler, passes, 0.2, wake_after=0.1)
    assert len(passes) >= 2, "no second pass although the scheduler was woken"
    assert passes[1] - started < 1


@pytest.mark.asyncio
async def test_without_a_wake_the_loop_keeps_its_interval():
    scheduler = PrintScheduler()
    scheduler._check_interval = 30
    passes: list[float] = []
    with patch.object(scheduler, "wake", wraps=scheduler.wake):
        await _run_loop(scheduler, passes, 0.2, wake_after=None)
    assert len(passes) == 1


@pytest.mark.asyncio
async def test_a_wake_during_a_pass_gets_its_own_pass():
    scheduler = PrintScheduler()
    scheduler._check_interval = 30
    passes: list[float] = []
    running = []

    async def check_queue():
        passes.append(time.monotonic())
        running.append(1)
        if len(passes) == 1:
            scheduler.wake()  # arrives while the first pass is running
            await asyncio.sleep(0.05)
        assert len(running) == 1, "two passes at once"
        running.pop()
        return False

    async def noop():
        return None

    scheduler.check_queue = check_queue
    scheduler._sample_chamber_temps = MagicMock()
    scheduler._clear_stale_dispatch_claims = lambda at_startup=False: noop()
    scheduler._close_stranded_printing_items = noop
    task = asyncio.create_task(scheduler.run())
    await asyncio.sleep(0.3)
    scheduler._running = False
    scheduler.wake()
    await asyncio.wait_for(task, 2)
    assert len(passes) >= 2


def test_forget_job_wakes_the_scheduler():
    scheduler = PrintScheduler()
    assert not scheduler._wake_event.is_set()
    scheduler.forget_job(41)
    assert scheduler._wake_event.is_set()


def test_the_loop_runs_in_a_second_event_loop_of_the_same_process():
    """The wake event is made by ``run()``: one made earlier is bound to the first loop that waited on it."""
    scheduler = PrintScheduler()
    scheduler._check_interval = 0.01

    async def run_once():
        passes: list[float] = []
        await _run_loop(scheduler, passes, 0.05, wake_after=None)
        return passes

    assert asyncio.run(run_once())
    assert asyncio.run(run_once()), "the second loop's run() died on the first loop's event"


@pytest.mark.asyncio
async def test_wake_again_after_sets_the_event_once_more():
    """A change the printer reports back later gets a second pass (#3615)."""
    scheduler = PrintScheduler()
    scheduler.wake(again_after=0.05)
    assert scheduler._wake_event.is_set()
    scheduler._wake_event.clear()
    await asyncio.sleep(0.01)
    assert not scheduler._wake_event.is_set()
    await asyncio.sleep(0.1)
    assert scheduler._wake_event.is_set()


def test_wake_again_after_without_a_running_loop_is_a_plain_wake():
    scheduler = PrintScheduler()
    scheduler.wake(again_after=3)
    assert scheduler._wake_event.is_set()
