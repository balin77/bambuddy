"""A model job bound to a printer by "Print anyway" (printer_id and target_model) can be edited."""

from __future__ import annotations

import pytest

from backend.tests.integration.test_queue_print_anyway_3659 import _model_job

pytestmark = [pytest.mark.asyncio, pytest.mark.integration]


async def test_patch_after_print_anyway_binding(async_client, db_session, printer_factory, archive_factory):
    left = await printer_factory(name="P1S left", model="P1S")
    await printer_factory(name="P1S right", model="P1S")
    archive = await archive_factory(left.id)
    item = await _model_job(db_session, archive.id)

    r = await async_client.post(
        f"/api/v1/queue/{item.id}/start", params={"printer_id": left.id, "skip_filament_check": "true"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["printer_id"] == left.id
    assert r.json()["target_model"] == "P1S"

    # An unrelated edit (e.g. the To do list's "Edit job" saving a changed option).
    r = await async_client.patch(f"/api/v1/queue/{item.id}", json={"timelapse": True})
    assert r.status_code == 200, r.text


async def test_edit_dialog_save_keeps_print_anyway(async_client, db_session, printer_factory, archive_factory):
    """The edit dialog opens a bound job on its printer and sends that printer back."""
    left = await printer_factory(name="P1S left", model="P1S")
    await printer_factory(name="P1S right", model="P1S")
    archive = await archive_factory(left.id)
    item = await _model_job(db_session, archive.id)
    r = await async_client.post(
        f"/api/v1/queue/{item.id}/start", params={"printer_id": left.id, "skip_filament_check": "true"}
    )
    assert r.status_code == 200, r.text

    r = await async_client.patch(
        f"/api/v1/queue/{item.id}",
        json={"printer_id": left.id, "target_model": None, "target_location": None, "timelapse": True},
    )
    assert r.status_code == 200, r.text
    await db_session.refresh(item)
    # The user only changed timelapse; the Print anyway decision survives.
    assert item.printer_id == left.id
    assert item.skip_filament_check is True
