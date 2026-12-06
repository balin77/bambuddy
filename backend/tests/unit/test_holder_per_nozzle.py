"""An external holder is a slot of its own on a nozzle no AMS feeds (an H2D with one AMS)."""

from backend.app.services.print_scheduler import PrintScheduler, _picture_slots
from backend.tests.unit.test_slot_hints_3634 import RED, _loaded_ams, _status


def _h2d_with_one_ams():
    """An AMS on the right nozzle (extruder 0); both holders empty, the left one (254) feeds nozzle 1."""
    vt = [{"id": 254, "tray_type": ""}, {"id": 255, "tray_type": ""}]
    status = _status(_loaded_ams(RED), vt=vt)
    status.raw_data["ams_extruder_map"] = {"0": 0}
    return status


def test_the_holder_of_the_nozzle_without_ams_is_an_empty_slot():
    slots = PrintScheduler()._reported_slots(_h2d_with_one_ams())

    holders = [s for s in slots if s["is_external"]]
    assert [(s["global_tray_id"], s["extruder_id"], s["empty"]) for s in holders] == [(254, 1, True)]


def test_the_picture_confirms_only_the_holder_of_the_nozzle_without_ams_as_empty():
    picture = _picture_slots(_h2d_with_one_ams())

    assert {s.global_tray_id: s.empty for s in picture if s.is_external} == {254: True, 255: False}


def test_an_ams_without_a_reported_nozzle_covers_every_holder():
    status = _h2d_with_one_ams()
    status.raw_data["ams_extruder_map"] = {}

    assert not [s for s in PrintScheduler()._reported_slots(status) if s["is_external"]]
    assert not any(s.empty for s in _picture_slots(status) if s.is_external)
