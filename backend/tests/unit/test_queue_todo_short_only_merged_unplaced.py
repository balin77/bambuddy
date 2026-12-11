"""A short-only job merged behind a closed bundle does not push later jobs out.

Printer 7 prints a job from tray 1 (Red, locked in the picture). Three jobs pinned
to it, in queue order: J1 misses Orange (slot 3 is empty: it fits), J2 is short
only on the Red spool in tray 1 (the locked tray: no slot, so it closes the
bundle and is merged behind it), J4 misses Orange too, exactly what
J1 misses. J4 needs nothing the entry does not already load: it should be listed
in the entry beside J1, not fall into ``more`` because J2's Red has no slot.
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

BLACK = ("PLA", "#000000", "Charcoal Black")
RED = ("PLA", "#C12E1F", "Red")
TEAL = ("PLA", "#3A8E8B", "Arctic Teal")
ORANGE = TodoFilament("PLA", "#FF8C00", "Orange")


def test_job_needing_nothing_more_stays_in_entry_after_short_merge():
    printers = {7: "MiniBobby"}
    slots = tuple(PictureSlot(0, i, i, False, False, 5, None, f[0], f[1]) for i, f in enumerate((BLACK, RED, TEAL)))
    empty = PictureSlot(0, 3, 3, False, False, 5, None, empty=True)
    hint = SlotHint(7, "free", picture=(*slots, empty), needed=frozenset({0, 1, 2}), running=frozenset({1}))
    jobs = [TodoJob(i, f"job{i}", frozenset({7}), 7, None, None, False, True) for i in (1, 2, 4)]
    holds = {
        1: [FilamentHold(1, 7, None, (ORANGE,))],
        2: [
            FilamentHold(
                2, 7, None, (TodoFilament(*RED, short=True, short_trays=(ShortTray(0, 1, 5.0),), required_grams=40.0),)
            )
        ],
        4: [FilamentHold(4, 7, None, (ORANGE,))],
    }
    body = build_todo(jobs, printers, holds, [], {}, [], slot_hints={7: hint})
    (entry,) = [e for g in body["groups"] for e in g["entries"] if e["kind"] == "load_filament"]
    listed = [j["id"] for j in entry["jobs"]]
    assert 4 in listed, (listed, entry["more"])
    assert entry["more"] is None
