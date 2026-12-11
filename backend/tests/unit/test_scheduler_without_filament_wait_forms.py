"""`_without_filament_wait` over the reason forms the matcher and collapse write."""

import pytest

from backend.app.services.print_scheduler import _asks_nothing_new, _collapse_waiting_reasons, _without_filament_wait

FW = "Waiting for filament: X1C-1 (needs PLA (Red)); X1C-2 (needs PLA (Blue), PETG (Black))"
NM = "No matching material/color. Waiting on PLA (Red), PLA (Blue) | Waiting for filament: X1C-4 (needs more filament)"
REF = "P1S-1 has no file-transfer sessions left (421 too many connections) — if this does not clear within a few minutes, restart the printer. Bambuddy will retry automatically"


@pytest.mark.parametrize(
    ("per_model", "expected"),
    [
        ([("X1C", FW), ("P1S", "Busy: P1S-1")], "P1S: Busy: P1S-1"),
        ([("X1C", f"{FW} | Offline: X1C-3"), ("P1S", "Busy: P1S-1")], "X1C: Offline: X1C-3; P1S: Busy: P1S-1"),
        ([("X1C", NM), ("P1S", f"{FW} | {REF}")], f"P1S: {REF}"),
        ([(None, FW), ("P1S", "Plate changer empty: P1S-2")], "P1S: Plate changer empty: P1S-2"),
        ([("X1C", FW), (None, "Offline, no Auto On smart plug: Z")], "unassigned: Offline, no Auto On smart plug: Z"),
        ([("X1C", FW), ("P1S", FW.replace("X1C", "P1S"))], ""),
    ],
)
def test_two_model_forms(per_model, expected):
    reason = _collapse_waiting_reasons(per_model)
    assert _without_filament_wait(reason) == expected


def test_one_model_form():
    assert _without_filament_wait(f"{FW} | Busy: X1C-5 | Offline: X1C-3") == "Busy: X1C-5 | Offline: X1C-3"


def test_busy_and_refused_left_ask_nothing_new():
    reason = _collapse_waiting_reasons([("X1C", f"{FW} | Busy: X1C-5"), ("P1S", REF)])
    assert _asks_nothing_new(_without_filament_wait(reason))
