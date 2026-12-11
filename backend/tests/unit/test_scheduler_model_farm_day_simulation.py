"""Realistic farm days for an "Any X1C" job over many scheduler passes.

A fake monotonic clock advances 30 s per pass (and jumps over quiet stretches,
where nothing changes and so nothing can be told). Every Queue Job Waiting is
recorded with its time. Two checks:

* storm: a notice whose request kinds were all in a notice of the same job
  less than 10 minutes before;
* lost: a request kind that appears after being absent for more than
  10 minutes (or never seen) and is not told in that pass.
"""

import time as _real_time
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import update

from backend.app.models.printer import Printer
from backend.app.services import print_scheduler as ps
from backend.app.services.print_scheduler import PrintScheduler, _wait_ask_kinds
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    _set,
    ctx,
)
from backend.tests.unit.test_scheduler_told_asks_model_and_edit import _trash

RETELL = ps.WAITING_RETELL_SECONDS


class Clock:
    def __init__(self):
        self.now = 100_000.0

    def proxy(self):
        clock = self

        class _T:
            def __getattr__(self, name):
                return getattr(_real_time, name)

            @staticmethod
            def monotonic():
                return clock.now

        return _T()


class Farm:
    def __init__(self, ctx, scheduler=None):
        self.ctx = ctx
        self.clock = Clock()
        self.scheduler = scheduler or PrintScheduler()
        self.waiting = AsyncMock()
        self.on: set[int] = set()
        self.idle: set[int] = set()  # idle printers (lack the colour if in unmatched)
        self.unmatched: set[int] = {1, 2, 3}  # no X1C has the colour -> idle never dispatches
        self.plates: dict[int, int | None] = {}
        self.plate_wait: set[int] = set()
        self.log: list[tuple[float, str | None, list[str]]] = []
        self.job = None

    async def plates_set(self, pid, remaining):
        async with self.ctx.session_maker() as db:
            await db.execute(
                update(Printer)
                .where(Printer.id == pid)
                .values(plate_capacity=None if remaining is None else 5, plates_remaining=remaining)
            )
            await db.commit()

    async def pass_(self, n=1, step=30.0):
        for _ in range(n):
            self.clock.now += step
            before = len(self.waiting.await_args_list)
            on, idle, unm, pw = set(self.on), set(self.idle), set(self.unmatched), set(self.plate_wait)
            await _run(
                self.ctx,
                self.scheduler,
                waiting=self.waiting,
                connected=lambda pid, on=on: pid in on,
                idle=lambda pid, idle=idle: pid in idle,
                unmatched_on=unm,
                extra_patches=(
                    patch.object(ps, "time", self.clock.proxy()),
                    patch(
                        "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
                        MagicMock(side_effect=lambda pid, pw=pw: pid in pw),
                    ),
                ),
            )
            told = [c.kwargs["waiting_reason"] for c in self.waiting.await_args_list[before:]]
            reason = (await _get(self.ctx, self.job)).waiting_reason
            self.log.append((self.clock.now, reason, told))

    def skip(self, seconds):
        """A quiet stretch: nothing changes, so the last reason stands throughout."""
        self.clock.now += seconds
        if self.log:
            self.log.append((self.clock.now, self.log[-1][1], []))

    def restart(self):
        self.scheduler = PrintScheduler()

    def analyse(self, ignore_filament_lost=False):
        storms, lost = [], []
        last_seen: dict[str, float] = {}
        notices: list[tuple[float, set[str], str]] = []
        prev_t = None
        for t, reason, told in self.log:
            kinds = _wait_ask_kinds(reason) if reason else set()
            for r in told:
                rk = _wait_ask_kinds(r)
                for nt, nk, nr in notices:
                    if t - nt < RETELL and rk <= nk:
                        storms.append(f"t={t - self.log[0][0]:.0f}s told {r!r} again {t - nt:.0f}s after {nr!r}")
                        break
                notices.append((t, rk, r))
            told_kinds = set().union(*(_wait_ask_kinds(r) for r in told)) if told else set()
            for k in kinds:
                seen = last_seen.get(k)
                # present in the previous pass -> continuing, else gap length
                if seen is None or (prev_t is not None and seen < prev_t and t - seen > RETELL):
                    if ignore_filament_lost and (k == "Waiting for filament" or "#" in k):
                        continue
                    if k not in told_kinds:
                        lost.append(f"t={t - self.log[0][0]:.0f}s new/returning {k!r} not told; reason {reason!r}")
            for k in kinds:
                last_seen[k] = t
            prev_t = t
        return storms, lost

    def dump(self):
        t0 = self.log[0][0]
        return "\n".join(f"{t - t0:7.0f} {r!r} -> {told}" for t, r, told in self.log)


async def _day(farm: Farm, *, restart_midday=False, trash=True):
    f = farm
    # Night: everything off.
    await f.pass_(3)
    f.skip(6 * 3600)
    # Morning: printers on one by one, each first idle (lacking the colour), then printing.
    for pid in (1, 2, 3):
        f.on.add(pid)
        f.idle.add(pid)
        await f.pass_(4)
        f.idle.discard(pid)
        await f.pass_(2)
    f.skip(2 * 3600)
    # X1C-2's plate changer empties after its print.
    await f.plates_set(2, 0)
    f.idle.add(2)
    await f.pass_(6)
    await f.plates_set(2, 5)
    f.idle.discard(2)
    await f.pass_(3)
    f.skip(3600)
    # Prints finishing in turns (idle, lacks colour), quick turnarounds.
    for pid in (1, 3, 1, 2, 3):
        f.idle.add(pid)
        await f.pass_(3)
        f.idle.discard(pid)
        await f.pass_(2)
    f.skip(1800)
    if restart_midday:
        f.restart()
        await f.pass_(3)
    # File trashed, restored after 20 min.
    if trash:
        await _trash(f.ctx, f.job, True)
        await f.pass_(4)
        f.skip(1200)
        await f.pass_(2)
        await _trash(f.ctx, f.job, False)
        await f.pass_(4)
    # Edit (forget_job) during a filament wait.
    f.idle.add(1)
    await f.pass_(3)
    f.scheduler.forget_job(f.job)
    await f.pass_(3)
    f.idle.discard(1)
    await f.pass_(2)
    f.skip(2 * 3600)
    # Plate changer empties again, hours later.
    await f.plates_set(2, 0)
    f.idle.add(2)
    await f.pass_(4)
    await f.plates_set(2, 5)
    f.idle.discard(2)
    await f.pass_(2)
    f.skip(1800)
    # Evening: printers off one by one, the last finishing idle first.
    for pid in (3, 2):
        f.on.discard(pid)
        await f.pass_(4)
        f.skip(900)
    f.idle.add(1)
    await f.pass_(4)
    f.idle.discard(1)
    f.on.discard(1)
    await f.pass_(4)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48", "onNL"])
@pytest.mark.parametrize("restart_midday", [False, True])
async def test_farm_day(ctx, mode, restart_midday):
    await _mode(ctx, on=mode != "off", hours={"off": None, "on48": "48", "onNL": ""}[mode])
    farm = Farm(ctx)
    farm.job = await _add_item(ctx)
    await _day(farm, restart_midday=restart_midday)
    # Mode on: a filament wait is told once per job (start, or priority with a limit), by design (#3587).
    storms, lost = farm.analyse(ignore_filament_lost=mode != "off")
    assert not storms and not lost, "\n".join(storms + lost) + "\n" + farm.dump()


async def _turns(farm: Farm, passes_each: int, rounds: int, *, x2_empty=True, x2_lacks=False):
    """X1C-1 (lacks the colour) and X1C-2 (plate changer empty) stand idle in turns; X1C-3 off."""
    f = farm
    f.on = {1, 2}
    f.unmatched = {1} | ({2} if x2_lacks else set())
    await f.plates_set(2, 0 if x2_empty else 5)
    for r in range(rounds):
        f.idle = {1} if r % 2 == 0 else {2}
        await f.pass_(passes_each)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48", "onNL"])
@pytest.mark.parametrize("passes_each", [2, 4, 8, 15])
async def test_two_printers_taking_turns_for_two_hours(ctx, mode, passes_each):
    await _mode(ctx, on=mode != "off", hours={"off": None, "on48": "48", "onNL": ""}[mode])
    farm = Farm(ctx)
    farm.job = await _add_item(ctx)
    await _turns(farm, passes_each, rounds=max(4, 240 // passes_each))
    storms, lost = farm.analyse(ignore_filament_lost=mode != "off")
    told = sum(len(t) for _, _, t in farm.log)
    assert not storms and not lost, f"{told} notices\n" + "\n".join(storms[:15] + lost[:15]) + "\n" + farm.dump()[:6000]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48"])
@pytest.mark.parametrize("period", [1, 2, 3, 7])
async def test_wifi_flap_while_others_print(ctx, mode, period):
    """X1C-1, X1C-2 print; X1C-3 drops off the network and back every ``period`` passes for an hour."""
    await _mode(ctx, on=mode != "off", hours="48" if mode != "off" else None)
    f = Farm(ctx)
    f.job = await _add_item(ctx)
    f.idle = set()
    for r in range(120 // period):
        f.on = {1, 2} if r % 2 == 0 else {1, 2, 3}
        await f.pass_(period)
    storms, lost = f.analyse(ignore_filament_lost=mode != "off")
    assert not storms and not lost, "\n".join(storms[:10] + lost[:10]) + "\n" + f.dump()[:4000]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48"])
@pytest.mark.parametrize("passes_each", [2, 5, 12])
async def test_three_requests_rotating(ctx, mode, passes_each):
    """One printer at a time stands idle: X1C-1 lacks the colour, X1C-2's changer is empty,
    X1C-3 waits for its plate to be confirmed; others print. Rotates for two hours."""
    await _mode(ctx, on=mode != "off", hours="48" if mode != "off" else None)
    await _set(ctx, "require_plate_clear", "true")
    f = Farm(ctx)
    f.job = await _add_item(ctx)
    f.on = {1, 2, 3}
    f.unmatched = {1}
    await f.plates_set(2, 0)
    for r in range(max(6, 240 // passes_each)):
        pid = (1, 2, 3)[r % 3]
        f.idle = {pid}
        f.plate_wait = {3} if pid == 3 else set()
        await f.pass_(passes_each)
    storms, lost = f.analyse(ignore_filament_lost=mode != "off")
    told = sum(len(t) for _, _, t in f.log)
    assert not storms and not lost, f"{told} notices\n" + "\n".join(storms[:10] + lost[:10]) + "\n" + f.dump()[:5000]


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48"])
@pytest.mark.parametrize("away_minutes", [3, 30])
async def test_trash_and_restore_during_standing_asks(ctx, mode, away_minutes):
    """X1C-2's changer empty and X1C-3 off (told); the file is trashed and restored."""
    await _mode(ctx, on=mode != "off", hours="48" if mode != "off" else None)
    f = Farm(ctx)
    f.job = await _add_item(ctx)
    f.on = {1, 2}
    await f.plates_set(2, 0)
    f.idle = {2}
    await f.pass_(4)
    f.skip(1800)
    await _trash(ctx, f.job, True)
    await f.pass_(3)
    f.skip(away_minutes * 60 - 90)
    await _trash(ctx, f.job, False)
    await f.pass_(4)
    f.skip(1800)
    await _trash(ctx, f.job, True)
    await f.pass_(3)
    # A restored file's asks, told before, stay quiet by design; only storms and the trash count here.
    storms, _ = f.analyse(ignore_filament_lost=mode != "off")
    trashed = [r for _, _, t in f.log for r in t if "trash" in r]
    assert not storms and len(trashed) == 2, "\n".join(storms) + "\n" + f.dump()


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["off", "on48"])
async def test_two_model_job_day(ctx, mode):
    """An X1C-or-P1S job: P1S-4 off, P1S-5 and the X1Cs take turns idle (lacking the colour / changer empty)."""
    await _mode(ctx, on=mode != "off", hours="48" if mode != "off" else None)
    f = Farm(ctx)
    f.job = await _add_item(ctx, variants=["X1C", "P1S"])
    f.on = {1, 2, 5}
    f.unmatched = {1, 5}
    await f.plates_set(2, 0)
    for r in range(60):
        f.idle = [{1}, {2}, {5}, set()][r % 4]
        await f.pass_(3)
    f.skip(3600)
    f.on = {1, 2, 4, 5}
    f.idle = set()
    await f.pass_(3)
    f.on = {1, 2, 5}
    f.skip(3600)
    await f.pass_(3)
    storms, lost = f.analyse(ignore_filament_lost=mode != "off")
    told = sum(len(t) for _, _, t in f.log)
    assert not storms and not lost, f"{told} notices\n" + "\n".join(storms[:10] + lost[:10]) + "\n" + f.dump()[:6000]
