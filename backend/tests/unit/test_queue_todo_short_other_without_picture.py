"""Print anyway on a model job's other printer that has no AMS picture.

The job lacks PETG on X1C-1 (the entry's printer, with a picture) and is only
short on X1C-2, for which no slot hint and so no picture was made this pass.
The entry names X1C-2 so its button still shows.
"""

from backend.app.services.queue_todo import (
    FilamentHold,
    PictureSlot,
    ShortTray,
    SlotHint,
    TodoFilament,
    TodoJob,
    build_todo,
)

GREEN = TodoFilament("PETG", "#00FF00", "Green")
RED_SHORT = TodoFilament("PLA", "#FF0000", "Red", short=True, short_trays=(ShortTray(0, 0, 5.0),), required_grams=30.0)


def _hint(pid):
    loaded = [("PLA", "#FF0000"), ("PLA", "#0000FF"), None, None]
    pics = tuple(
        PictureSlot(0, i, i, False, False, 1, 0, *(slot or ("", "")), empty=slot is None)
        for i, slot in enumerate(loaded)
    )
    free = tuple(s.as_hint_slot() for s in pics if not s.loaded)
    return SlotHint(pid, "free", free, picture=pics, loaded=tuple(s.as_hint_slot() for s in pics if s.loaded))


def test_short_printer_without_picture_is_named():
    todo = build_todo(
        [TodoJob(90, "NoPic", frozenset({1, 2}), None, "x1c", "X1C", False, True)],
        {1: "X1C-1", 2: "X1C-2"},
        {90: [FilamentHold(90, 1, "X1C", (GREEN,)), FilamentHold(90, 2, "X1C", (RED_SHORT,))]},
        [],
        {},
        [],
        slot_hints={1: _hint(1)},
        printer_models={1: "X1C", 2: "X1C"},
        idle_printers={1, 2},
    )
    [job] = [j for g in todo["groups"] for e in g["entries"] for j in e["jobs"]]
    pictured = {p["printer_id"] for g in todo["groups"] for e in g["entries"] for p in e.get("ams_pictures") or []}
    assert job["short_only_printer_ids"] == [2]
    assert 2 not in pictured
    assert job["short_only_elsewhere"] == [{"id": 2, "name": "X1C-2"}]
