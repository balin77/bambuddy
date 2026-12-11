"""Priority notices of copies and of different jobs, broad combinations.

Realistic rows: a two-model job as the API stores it (no library file, no archive on
the row), copies sharing the source's columns; an archive reprint (archive only).
Checks per pass: copies gaining priority send at most one priority notice; every
different job (another file) gaining priority is told. Plus the storm/lost analysis
of the notice matrix.
"""

import pytest
from sqlalchemy import select

from backend.app.models.print_queue import PrintQueueItem, PrintQueueVariant
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (  # noqa: F401
    _add_item,
    _mode,
    _naive_utc,
    _set,
    ctx,
)
from backend.tests.unit.test_scheduler_model_notice_matrix import MODES, MFarm, _rotation


async def _copy(ctx, src_id, age_hours):
    async with ctx.session_maker() as db:
        src = (await db.execute(select(PrintQueueItem).where(PrintQueueItem.id == src_id))).scalar_one()
        item = PrintQueueItem(
            status="pending",
            position=src.position + 1,
            library_file_id=src.library_file_id,
            archive_id=src.archive_id,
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


SOURCES = {
    "library": {},
    "variants": {"variants": ["X1C", "P1S"], "library_file_id": None},
    "archive": {"library_file_id": None, "archive_id": 991},
}


def _priority_per_pass(f: MFarm):
    return [[r for r in told if r.endswith("has priority")] for _, _, told in f.log]


@pytest.mark.asyncio
@pytest.mark.parametrize("source", list(SOURCES))
@pytest.mark.parametrize("mode", ["on48"])
@pytest.mark.parametrize("passes_each", [1, 3])
async def test_copies_priority_once_a_pass(ctx, source, mode, passes_each):
    on, hours = MODES[mode]
    await _mode(ctx, on=on, hours=hours)
    await _set(ctx, "require_plate_clear", "true")
    f = MFarm(ctx)
    f.jobs.append(await _add_item(ctx, age_hours=1, **SOURCES[source]))
    for c in (1, 2):
        f.jobs.append(await _copy(ctx, f.jobs[0], 1 + c))
    await _rotation(f, passes_each, rounds=28, restart_at=17, edit_at=24, priority_at=10)
    many = [(i, p) for i, p in enumerate(_priority_per_pass(f)) if len(p) > 1]
    storms, lost = f.analyse(True, 3)
    assert not many and not storms and not lost, f"{many[:3]}\n" + "\n".join(storms[:8] + lost[:8]) + "\n" + f.dump()


@pytest.mark.asyncio
@pytest.mark.parametrize("source", list(SOURCES))
async def test_two_jobs_each_priority_told(ctx, source):
    """Two different jobs (own files / own archives / own variant files) reach priority together."""
    await _mode(ctx, on=True, hours="48")
    await _set(ctx, "require_plate_clear", "true")
    f = MFarm(ctx)
    extra = dict(SOURCES[source])
    a = await _add_item(ctx, age_hours=1, **extra)
    if "archive_id" in extra:
        extra["archive_id"] = 992
    b = await _add_item(ctx, age_hours=1, **extra)
    f.jobs = [a, b]
    f.on = {1, 2, 3, 4, 5}
    f.idle = {1, 2, 3, 4, 5}
    f.unmatched = {1, 2, 3, 4, 5}
    await f.pass_(2)
    await f.age(60)
    await f.pass_(2)
    pri = [p for p in _priority_per_pass(f) if p]
    assert pri and len(pri[0]) == 2, f.dump()
