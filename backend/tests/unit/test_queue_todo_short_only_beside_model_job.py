"""A short-only job listed beside a model job does not take the model job's
other printer away.

Printers 1 (full AMS) and 2 (X1C, idle). J1 "Any X1C" misses Orange on 1 and is
short-only (Red) on 2. J2 (pinned to 1) misses Yellow, does not fit, the bundle
closes and J2 waits in ``more``. J3 (pinned to 1) is short-only on 1 and is
listed in the entry: J1 keeps its Print anyway on printer 2.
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
PERI = ("PLA", "#A3B5E0", "Pastel Periwinkle")
SHORT_RED = TodoFilament(*RED, short=True, short_trays=(ShortTray(0, 1, 5.0),), required_grams=40.0)


def _hint():
    slots = tuple(
        PictureSlot(0, i, i, False, False, 5, None, f[0], f[1]) for i, f in enumerate((BLACK, RED, TEAL, PERI))
    )
    external = PictureSlot(255, 0, 254, False, True, None, None)
    return SlotHint(1, "all_needed", picture=(*slots, external), needed=frozenset({0, 1, 2, 3}))


def _body(with_j3: bool):
    printers = {1: "X1C-1", 2: "X1C-2"}
    jobs = [
        TodoJob(1, "J1", frozenset({1, 2}), None, "x1c", "X1C", False, True),
        TodoJob(2, "J2", frozenset({1}), 1, None, None, False, True),
    ]
    holds = {
        1: [
            FilamentHold(1, 1, "X1C", (TodoFilament("PLA", "#FF8C00", "Orange"),)),
            FilamentHold(1, 2, "X1C", (SHORT_RED,)),
        ],
        2: [FilamentHold(2, 1, None, (TodoFilament("PLA", "#F4EE2A", "Yellow"),))],
    }
    if with_j3:
        jobs.append(TodoJob(3, "J3", frozenset({1}), 1, None, None, False, True))
        holds[3] = [FilamentHold(3, 1, None, (SHORT_RED,))]
    return build_todo(jobs, printers, holds, [], {}, [], slot_hints={1: _hint()}, idle_printers={1, 2})


def _j1_short_on(body):
    return {
        pid
        for g in body["groups"]
        for e in g["entries"]
        for j in e["jobs"]
        if j["id"] == 1 and j["can_start"]
        for pid in j["short_only_printer_ids"]
    }


def test_j1_offered_on_printer_2_without_j3():
    assert 2 in _j1_short_on(_body(False))


def test_j1_keeps_print_anyway_on_printer_2_when_a_short_only_job_joins_its_entry():
    body = _body(True)
    assert 2 in _j1_short_on(body), body
