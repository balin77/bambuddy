"""Two "Print anyway" starts on the same printer before the next pass.

The start route refuses Print anyway on a printer that prints or that the last
pass kept/claimed (`_printers_not_free_for_start`), because the job would be
bound there and print, with its filament check off, after the job ahead of it,
on whatever is left. A first Print anyway binds/releases job A to printer P and
calls `forget_job(A)`, which even drops P from `_taken_printers` when P was kept
for A. Until the next pass claims P, a second Print anyway for job B on P is
accepted: B is bound to P with `skip_filament_check` behind A.
"""

from __future__ import annotations

import pytest

from backend.app.models.print_queue import PrintQueueItem
from backend.app.services.print_scheduler import scheduler
from backend.tests.integration.test_queue_print_anyway_3659 import _model_job
from backend.tests.integration.test_queue_start_on_printer import _start, two_printers  # noqa: F401

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_second_model_job_print_anyway_on_same_printer(async_client, db_session, two_printers):
    left, _right, archive = two_printers
    first = await _model_job(db_session, archive.id)
    second = await _model_job(db_session, archive.id, position=2)

    r1 = await _start(async_client, first.id, left.id, skip=True)
    assert r1.status_code == 200, r1.text
    r2 = await _start(async_client, second.id, left.id, skip=True)

    await db_session.refresh(second)
    # Expected (as for a printer the pass already claimed): refused, nothing bound.
    assert r2.status_code == 409, (r2.status_code, second.printer_id, second.skip_filament_check)


async def test_second_print_anyway_after_the_kept_job_started(async_client, db_session, two_printers):
    left, _right, archive = two_printers
    kept_for = []
    for pos in (1, 2):
        item = PrintQueueItem(
            printer_id=left.id,
            archive_id=archive.id,
            status="pending",
            position=pos,
            waiting_reason="Waiting for filament: PLA (40 g left, needs 120 g) · has priority",
        )
        db_session.add(item)
        await db_session.commit()
        await db_session.refresh(item)
        kept_for.append(item)
    first, second = kept_for

    taken, kept = scheduler._taken_printers, scheduler._reserved_for
    scheduler._taken_printers = frozenset({left.id})
    scheduler._reserved_for = {left.id: first.id}
    try:
        # Before: Print anyway on the second job is refused (printer kept for the first).
        r0 = await _start(async_client, second.id, left.id, skip=True)
        assert r0.status_code == 409, r0.text
        r1 = await _start(async_client, first.id, left.id, skip=True)
        assert r1.status_code == 200, r1.text
        r2 = await _start(async_client, second.id, left.id, skip=True)
    finally:
        scheduler._taken_printers, scheduler._reserved_for = taken, kept

    await db_session.refresh(second)
    assert r2.status_code == 409, (r2.status_code, second.skip_filament_check)
