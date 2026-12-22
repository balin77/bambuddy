"""A runout asks for the filament the print really used on that tray, not the file's colour.

The matcher can put a slot on a spool of another colour, the trays can be picked
by hand, and a print need not come from the queue at all. What each tray held
while the print ran is noted (``print_tray_memory``) and wins over the file.
"""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from backend.app.services import print_tray_memory
from backend.app.services.queue_todo import PausedInfo, TodoFilament, pause_cause, runout_picture
from backend.tests.unit.test_queue_todo_paused_runout_picture_3648 import (
    LITE_A4_RUNOUT,
    _slots,
    _tray,
)


def _state(state, trays):
    return SimpleNamespace(
        state=state,
        raw_data={"ams": [{"id": 0, "info": "1002", "tray": trays}], "vt_tray": [{"id": 254}]},
        ams_extruder_map={},
        extruder_slots={},
        tray_now=255,
        fila_switch=None,
        model="A1",
    )


WHITE_IN_A4 = [_tray(0, "PLA", "000000FF"), _tray(1), _tray(2), _tray(3, "PLA", "F4EFEBFF")]
A4_RAN_OUT = [_tray(0, "PLA", "000000FF"), _tray(1), _tray(2), _tray(3)]


class TestTrayMemory:
    def test_keeps_what_a_tray_held_after_it_reports_nothing(self):
        print_tray_memory.observe(1, _state("RUNNING", WHITE_IN_A4))
        print_tray_memory.observe(1, _state("PAUSE", A4_RAN_OUT))
        held = print_tray_memory.loaded_during_print(1)
        assert held[3] == TodoFilament("PLA", "#F4EFEB")
        assert held[0] == TodoFilament("PLA", "#000000")

    def test_a_spool_swapped_during_the_print_is_the_one_kept(self):
        print_tray_memory.observe(1, _state("RUNNING", WHITE_IN_A4))
        swapped = [_tray(0, "PLA", "000000FF"), _tray(1), _tray(2), _tray(3, "PETG", "FF0000FF")]
        print_tray_memory.observe(1, _state("RUNNING", swapped))
        assert print_tray_memory.loaded_during_print(1)[3] == TodoFilament("PETG", "#FF0000")

    def test_forgotten_when_the_print_ends_and_kept_per_printer(self):
        print_tray_memory.observe(1, _state("RUNNING", WHITE_IN_A4))
        print_tray_memory.observe(2, _state("RUNNING", WHITE_IN_A4))
        print_tray_memory.observe(1, _state("FINISH", WHITE_IN_A4))
        assert print_tray_memory.loaded_during_print(1) == {}
        assert 3 in print_tray_memory.loaded_during_print(2)
        print_tray_memory.observe(2, _state("IDLE", A4_RAN_OUT))
        assert print_tray_memory.loaded_during_print(2) == {}


class TestRunningPrintNeeds:
    @staticmethod
    def _patch(monkeypatch, *, mapping, item=None, requirements=None, archive=None, file_filaments=None):
        import backend.app.main as main
        from backend.app.api.routes import print_queue
        from backend.app.services.print_scheduler import scheduler

        state = SimpleNamespace(print_ams_mapping=mapping, raw_data={}, gcode_file="", subtask_name="")
        monkeypatch.setattr(print_queue.printer_manager, "get_status", lambda pid: state)
        monkeypatch.setattr(scheduler, "_get_filament_requirements", AsyncMock(return_value=requirements))
        monkeypatch.setattr(main, "running_print_archive", AsyncMock(return_value=archive))
        monkeypatch.setattr(print_queue, "_file_filaments", lambda path, plate: file_filaments or [])
        return SimpleNamespace(scalar=AsyncMock(return_value=item))

    async def test_a_queue_job_matched_to_another_colour_asks_for_the_tray(self, monkeypatch):
        from backend.app.api.routes.print_queue import _running_print_needs

        print_tray_memory.observe(1, _state("RUNNING", WHITE_IN_A4))
        item = SimpleNamespace(id=7, ams_mapping="[3]", filament_overrides=None)
        db = self._patch(
            monkeypatch, mapping=[3], item=item, requirements=[{"slot_id": 1, "type": "PLA", "color": "#F5A9B8"}]
        )
        assert await _running_print_needs(db, 1) == {3: TodoFilament("PLA", "#F4EFEB")}

    async def test_a_print_from_the_archive_asks_for_the_tray(self, monkeypatch):
        from backend.app.api.routes.print_queue import _running_print_needs

        print_tray_memory.observe(1, _state("RUNNING", WHITE_IN_A4))
        db = self._patch(
            monkeypatch,
            mapping=[3],
            archive=SimpleNamespace(file_path="archive/1/x.3mf"),
            file_filaments=[{"slot_id": 1, "type": "PLA", "color": "#F5A9B8"}],
        )
        assert await _running_print_needs(db, 1) == {3: TodoFilament("PLA", "#F4EFEB")}

    async def test_the_same_colour_keeps_the_jobs_name(self, monkeypatch):
        from backend.app.api.routes.print_queue import _running_print_needs

        print_tray_memory.observe(1, _state("RUNNING", WHITE_IN_A4))
        item = SimpleNamespace(
            id=7,
            ams_mapping=None,
            filament_overrides='[{"slot_id": 1, "type": "PLA", "color": "#F4EFEB", "color_name": "Cotton White", "force_color_match": true}]',
        )
        db = self._patch(
            monkeypatch, mapping=[3], item=item, requirements=[{"slot_id": 1, "type": "PLA", "color": "#F5A9B8"}]
        )
        needs = await _running_print_needs(db, 1)
        assert (needs[3].color, needs[3].color_name) == ("#F4EFEB", "Cotton White")

    async def test_trays_the_print_does_not_use_are_left_out(self, monkeypatch):
        from backend.app.api.routes.print_queue import _running_print_needs

        print_tray_memory.observe(1, _state("RUNNING", WHITE_IN_A4))
        item = SimpleNamespace(id=7, ams_mapping=None, filament_overrides=None)
        db = self._patch(
            monkeypatch, mapping=[3], item=item, requirements=[{"slot_id": 1, "type": "PLA", "color": "#F4EFEB"}]
        )
        assert set(await _running_print_needs(db, 1)) == {3}

    async def test_without_a_mapping_the_trays_held_are_used(self, monkeypatch):
        from backend.app.api.routes.print_queue import _running_print_needs

        print_tray_memory.observe(1, _state("RUNNING", WHITE_IN_A4))
        db = self._patch(monkeypatch, mapping=[])
        assert (await _running_print_needs(db, 1))[3] == TodoFilament("PLA", "#F4EFEB")

    async def test_nothing_noted_keeps_the_file_colour(self, monkeypatch):
        from backend.app.api.routes.print_queue import _running_print_needs

        item = SimpleNamespace(id=7, ams_mapping=None, filament_overrides=None)
        db = self._patch(
            monkeypatch, mapping=[3], item=item, requirements=[{"slot_id": 1, "type": "PLA", "color": "#F5A9B8"}]
        )
        assert await _running_print_needs(db, 1) == {3: TodoFilament("PLA", "#F5A9B8")}


def test_the_runout_picture_asks_for_white_after_the_tray_emptied():
    """End to end below the route: A4 held white, ran out and reports nothing; the picture asks white."""
    print_tray_memory.observe(1, _state("RUNNING", WHITE_IN_A4))
    print_tray_memory.observe(1, _state("PAUSE", A4_RAN_OUT))
    ams = [{"id": 0, "info": "1002", "tray": A4_RAN_OUT}]
    info = PausedInfo(
        "x", 15, 100, pause_cause([LITE_A4_RUNOUT]), slots=_slots(ams), needs=print_tray_memory.loaded_during_print(1)
    )
    _picture, filaments = runout_picture(info, 1, "A1")
    assert [(f.type, f.color) for f in filaments] == [("PLA", "#F4EFEB")]
