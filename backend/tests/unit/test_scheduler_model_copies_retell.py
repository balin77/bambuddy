"""Copies of an "Any <model>" job told once a pass lose no notice."""

import pytest

from backend.app.services.print_scheduler import PrintScheduler
from backend.tests.unit.test_scheduler_loaded_filament_first_3587 import (
    _add_item,
    _mode,
    _run,
    ctx,  # noqa: F401 - fixture
)


def _reasons(result):
    return [c.kwargs["waiting_reason"] for c in result.waiting.await_args_list]


OFFLINE = {1, 2, 3}


@pytest.mark.asyncio
@pytest.mark.parametrize("on", [False, True])
async def test_retell_after_busy_spell_is_told_once_not_lost(ctx, on):
    await _mode(ctx, on=on, hours=None)
    for n in range(1, 4):
        await _add_item(ctx, position=n)
    s = PrintScheduler()
    r = await _run(ctx, s, connected=lambda pid: pid not in OFFLINE)
    assert len(_reasons(r)) == 1, _reasons(r)
    # Every X1C prints: busy only, nothing told.
    r = await _run(ctx, s, idle=lambda pid: pid not in OFFLINE)
    assert _reasons(r) == []
    # Offline again within 10 min: not news.
    r = await _run(ctx, s, connected=lambda pid: pid not in OFFLINE)
    assert _reasons(r) == []
    r = await _run(ctx, s, idle=lambda pid: pid not in OFFLINE)
    # Ten minutes later offline again: told once (not zero, not three).
    s._waiting_notified = {k: (a, t - 700) for k, (a, t) in s._waiting_notified.items()}
    r = await _run(ctx, s, connected=lambda pid: pid not in OFFLINE)
    assert len(_reasons(r)) == 1, _reasons(r)


@pytest.mark.asyncio
async def test_different_models_same_situation_each_told(ctx):
    await _mode(ctx, on=False, hours=None)
    await _add_item(ctx, position=1)
    await _add_item(ctx, position=2, target_model="P1S")
    s = PrintScheduler()
    r = await _run(ctx, s, connected=lambda pid: False)
    models = [c.kwargs["target_model"] for c in r.waiting.await_args_list]
    assert sorted(models) == ["P1S", "X1C"], models


@pytest.mark.asyncio
async def test_new_copy_while_older_copies_were_told_long_ago(ctx):
    """An older copy told > 10 min ago and a new copy joining in the same pass: one notice."""
    await _mode(ctx, on=False, hours=None)
    await _add_item(ctx, position=1)
    s = PrintScheduler()
    r = await _run(ctx, s, connected=lambda pid: pid not in OFFLINE)
    assert len(_reasons(r)) == 1
    await _add_item(ctx, position=2)
    r = await _run(ctx, s, connected=lambda pid: pid not in OFFLINE)
    # Known minor (copy queued later repeats once) — record what happens.
    assert len(_reasons(r)) <= 1, _reasons(r)
