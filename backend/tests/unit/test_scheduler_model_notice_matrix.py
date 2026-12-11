"""Queue Job Waiting over many passes, broad combinations.

A multi-job farm on top of the farm-day simulator: copies, short spools, refused
uploads, priority reached during the run (created_at aged), restart, edit, trash.

Checks (job-agnostic, since copies carry the same name):
* storm: a notice whose request kinds were all in a notice less than 10 minutes before
  (the same pass counts). With copies only notices of one pass count: copies are
  told once a pass, and a copy may repeat what another told a pass before;
* lost: a request kind of any job that is new or back after more than 10 minutes and
  is told by no notice in that pass (mode on: filament kinds are told only at
  start/priority, so they are left out).
"""

import itertools
from datetime import timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from sqlalchemy import select, update

from backend.app.models.print_queue import PrintQueueItem
from backend.app.models.printer import Printer
from backend.app.services import print_scheduler as ps
from backend.app.services.print_scheduler import (
    _HAS_PRIORITY,
    _PRIORITY_IN_RE,
    PrintScheduler,
    _wait_ask_kinds,
    _without_filament_wait,
)
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _get,
    _mode,
    _run,
    _set,
    ctx,
)
from backend.tests.unit.test_scheduler_model_farm_day_simulation import Clock
from backend.tests.unit.test_scheduler_told_asks_model_and_edit import _trash

RETELL = ps.WAITING_RETELL_SECONDS


def _is_filament_kind(k: str) -> bool:
    return k == "Waiting for filament" or "#" in k or k.startswith("Not enough") or "needs" in k or " g" in k


class MFarm:
    def __init__(self, ctx):
        self.ctx = ctx
        self.clock = Clock()
        self.scheduler = PrintScheduler()
        self.waiting = AsyncMock()
        self.on: set[int] = set()
        self.idle: set[int] = set()
        self.unmatched: set[int] = {1, 2, 3, 4, 5}
        self.short: set[int] = set()
        self.plate_wait: set[int] = set()
        self.jobs: list[int] = []
        self.more: tuple = ()
        self.log: list[tuple[float, dict[int, str | None], list[str]]] = []

    async def plates_set(self, pid, remaining):
        async with self.ctx.session_maker() as db:
            await db.execute(
                update(Printer)
                .where(Printer.id == pid)
                .values(plate_capacity=None if remaining is None else 5, plates_remaining=remaining)
            )
            await db.commit()

    async def age(self, hours):
        async with self.ctx.session_maker() as db:
            for jid in self.jobs:
                item = (await db.execute(select(PrintQueueItem).where(PrintQueueItem.id == jid))).scalar_one()
                item.created_at = item.created_at - timedelta(hours=hours)
            await db.commit()

    async def refuse(self, pid):
        """Printer ``pid`` refused the upload of the first job (as `_launch_uploads` would report)."""
        from backend.app.services.bambu_ftp import FtpFailureKind as K

        async with self.ctx.session_maker() as db:
            item = (await db.execute(select(PrintQueueItem).where(PrintQueueItem.id == self.jobs[0]))).scalar_one()
            printer = (await db.execute(select(Printer).where(Printer.id == pid))).scalar_one()
            item.printer_id = pid
            await db.commit()
            with (
                patch.object(ps, "time", self.clock.proxy()),
                patch(
                    "backend.app.services.notification_service.notification_service.on_queue_job_waiting", self.waiting
                ),
                patch("backend.app.services.print_scheduler.ws_manager.send_queue_item_failed", AsyncMock()),
            ):
                before = len(self.waiting.await_args_list)
                await self.scheduler._requeue_after_upload_refused(db, item, printer, "refused", None, K.NETWORK)
                told = [c.kwargs["waiting_reason"] for c in self.waiting.await_args_list[before:]]
        self.log.append((self.clock.now, {}, told))

    async def pass_(self, n=1, step=30.0):
        for _ in range(n):
            self.clock.now += step
            before = len(self.waiting.await_args_list)
            on, idle, unm, pw, sh = (
                set(self.on),
                set(self.idle),
                set(self.unmatched),
                set(self.plate_wait),
                set(self.short),
            )
            await _run(
                self.ctx,
                self.scheduler,
                waiting=self.waiting,
                connected=lambda pid, on=on: pid in on,
                idle=lambda pid, idle=idle: pid in idle,
                unmatched_on=unm,
                short=sh,
                extra_patches=(
                    patch.object(ps, "time", self.clock.proxy()),
                    patch(
                        "backend.app.services.print_scheduler.printer_manager.is_awaiting_plate_clear",
                        MagicMock(side_effect=lambda pid, pw=pw: pid in pw),
                    ),
                    *self.more,
                ),
            )
            told = [c.kwargs["waiting_reason"] for c in self.waiting.await_args_list[before:]]
            reasons = {}
            for jid in self.jobs:
                it = await _get(self.ctx, jid)
                reasons[jid] = it.waiting_reason if it.status == "pending" else f"<{it.status}>"
            self.log.append((self.clock.now, reasons, told))

    def skip(self, seconds):
        self.clock.now += seconds
        if self.log:
            self.log.append((self.clock.now, dict(self.log[-1][1]), []))

    def restart(self):
        self.scheduler = PrintScheduler()

    def analyse(self, mode_on, copies=1):
        storms, lost = [], []
        notices: list[tuple[float, set[str], str]] = []
        last_seen: dict[tuple[int, str], float] = {}
        prev_t = None
        t0 = self.log[0][0]
        for t, reasons, told in self.log:
            for r in told:
                rk = _wait_ask_kinds(r)
                for nt, nk, nr in notices:
                    if (t - nt < RETELL if copies == 1 else t == nt) and rk and rk <= nk:
                        storms.append(f"t={t - t0:.0f}s told {r!r} again {t - nt:.0f}s after {nr!r}")
                        break
                notices.append((t, rk, r))
            told_kinds = set().union(*(_wait_ask_kinds(r) for r in told)) if told else set()
            for jid, reason in reasons.items():
                if not reason or reason.startswith("<"):
                    continue
                body = (
                    _without_filament_wait(_PRIORITY_IN_RE.sub("", reason).removesuffix(_HAS_PRIORITY))
                    if mode_on
                    else reason
                )
                for k in _wait_ask_kinds(reason):
                    if mode_on and k not in _wait_ask_kinds(body):
                        continue
                    seen = last_seen.get((jid, k))
                    if seen is None or (prev_t is not None and seen < prev_t and t - seen > RETELL):
                        if mode_on and _is_filament_kind(k):
                            continue
                        if k not in told_kinds:
                            lost.append(f"t={t - t0:.0f}s job {jid} new/returning {k!r} not told; reason {reason!r}")
                    last_seen[(jid, k)] = t
            prev_t = t
        return storms, lost

    def dump(self, limit=8000):
        t0 = self.log[0][0]
        return "\n".join(f"{t - t0:7.0f} {r} -> {told}" for t, r, told in self.log)[:limit]


MODES = {"off": (False, None), "on48": (True, "48"), "onNL": (True, "")}


async def _setup(ctx, mode, variants, copies, age=1):
    on, hours = MODES[mode]
    await _mode(ctx, on=on, hours=hours)
    await _set(ctx, "require_plate_clear", "true")
    f = MFarm(ctx)
    f.jobs.append(await _add_item(ctx, variants=variants, age_hours=age))
    for c in range(1, copies):
        f.jobs.append(await _add_copy(ctx, f.jobs[0], age + c))
    return f


async def _add_copy(ctx, src_id, age_hours):
    """A copy of job ``src_id`` sharing its library file and variant files (as "copies" in the queue)."""
    from backend.app.models.print_queue import PrintQueueVariant
    from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import _naive_utc

    async with ctx.session_maker() as db:
        src = (await db.execute(select(PrintQueueItem).where(PrintQueueItem.id == src_id))).scalar_one()
        item = PrintQueueItem(
            status="pending",
            position=src.position + 1,
            library_file_id=src.library_file_id,
            target_model=src.target_model,
            created_at=_naive_utc(age_hours),
        )
        db.add(item)
        await db.flush()
        for v in (
            await db.execute(select(PrintQueueVariant).where(PrintQueueVariant.queue_item_id == src_id))
        ).scalars():
            db.add(
                PrintQueueVariant(
                    queue_item_id=item.id,
                    position=v.position,
                    library_file_id=v.library_file_id,
                    target_model=v.target_model,
                )
            )
        await db.commit()
        return item.id


async def _rotation(
    f: MFarm,
    passes_each: int,
    rounds: int,
    restart_at=None,
    edit_at=None,
    trash_at=None,
    priority_at=None,
    refuse_at=None,
):
    """Each round one situation on one printer; others print (busy) or are as set."""
    await f.plates_set(2, 0)
    f.on = {1, 2, 3, 4, 5}
    f.unmatched = {1, 4}
    f.short = {5}
    situations = [
        ("lack", {1}, set(), {1, 2, 3, 4, 5}),
        ("short", {5}, set(), {1, 2, 3, 4, 5}),
        ("plate_empty", {2}, set(), {1, 2, 3, 4, 5}),
        ("plate_confirm", {3}, {3}, {1, 2, 3, 4, 5}),
        ("offline", set(), set(), {1, 2, 4, 5}),
        ("lack_p1s", {4}, set(), {1, 2, 3, 4, 5}),
        ("all_busy", set(), set(), {1, 2, 3, 4, 5}),
    ]
    for r in range(rounds):
        name, idle, pw, on = situations[r % len(situations)]
        f.idle, f.plate_wait, f.on = set(idle), set(pw), set(on)
        if r == restart_at:
            f.restart()
        if r == edit_at:
            for j in f.jobs:
                f.scheduler.forget_job(j)
        if r == trash_at:
            for j in f.jobs:
                await _trash(f.ctx, j, True)
        if trash_at is not None and r == trash_at + 2:
            for j in f.jobs:
                await _trash(f.ctx, j, False)
        if r == priority_at:
            await f.age(60)
        if r == refuse_at:
            await f.refuse(3)
        await f.pass_(passes_each)
        if r % 5 == 4:
            f.skip(900)


COMBOS = list(
    itertools.product(
        ["off", "on48", "onNL"],
        [None, ["X1C", "P1S"]],
        [1, 3],
        [1, 3, 8],
    )
)


@pytest.mark.asyncio
@pytest.mark.parametrize("mode,variants,copies,passes_each", COMBOS)
async def test_rotation_matrix(ctx, mode, variants, copies, passes_each):
    f = await _setup(ctx, mode, variants, copies)
    await _rotation(f, passes_each, rounds=42, restart_at=17, edit_at=24, trash_at=30, priority_at=10, refuse_at=36)
    storms, lost = f.analyse(MODES[mode][0], copies)
    assert not storms and not lost, "\n".join(storms[:12] + lost[:12]) + "\n" + f.dump()
