"""`_asks_nothing_new` reads each part of a two-model reason.

One whose last model part is a refused upload still asks something when the
first model's printer needs the user (offline without plug, plate changer empty).
"""

from backend.app.services.print_scheduler import (
    _asks_nothing_new,
    _collapse_waiting_reasons,
    _refused_upload_hold_reason,
)


def test_two_model_offline_plus_refused_upload_asks_something():
    reason = _collapse_waiting_reasons(
        [
            ("X1C", "Offline, no Auto On smart plug: X1C-1"),
            ("P1S", _refused_upload_hold_reason("P1S-1", None)),
        ]
    )
    assert reason.startswith("X1C: Offline"), reason
    assert not _asks_nothing_new(reason), reason
