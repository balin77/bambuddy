"""A model job keeps Print anyway on its other short printer when a short-only
job joins its entry.

P1 (id 1) has one empty slot, P2 (id 2) has the job's Red loaded but short.
A (model job, idle P1+P2): misses Orange on P1, short Red on P2 -> opens P1,
P2 with Print anyway. C (pinned P1) misses Yellow: no slot, the bundle closes,
C goes to ``more``. B (pinned P1) is short only on Red and is listed in the
entry; A still gets its Print anyway on P2.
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


def _hint(pid):
    slots = tuple(PictureSlot(0, i, i, False, False, 5, None, f[0], f[1]) for i, f in enumerate((BLACK, RED, TEAL)))
    empty = PictureSlot(0, 3, 3, False, False, 5, None, empty=True)
    return SlotHint(pid, "free", picture=(*slots, empty), needed=frozenset({0, 1, 2}))


def _red_short():
    return TodoFilament(*RED, short=True, short_trays=(ShortTray(0, 1, 5.0),), required_grams=40.0)


def _body(with_b: bool):
    printers = {1: "P1", 2: "P2"}
    a = TodoJob(1, "A", frozenset({1, 2}), None, "p1s", "P1S", False, True)
    c = TodoJob(2, "C", frozenset({1}), 1, None, None, False, True)
    b = TodoJob(3, "B", frozenset({1}), 1, None, None, False, True)
    holds = {
        1: [
            FilamentHold(1, 1, None, (TodoFilament("PLA", "#FF8C00", "Orange"),)),
            FilamentHold(1, 2, None, (_red_short(),)),
        ],
        2: [FilamentHold(2, 1, None, (TodoFilament("PLA", "#F4EE2A", "Yellow"),))],
        3: [FilamentHold(3, 1, None, (_red_short(),))],
    }
    jobs = [a, c, b] if with_b else [a, c]
    return build_todo(jobs, printers, holds, [], {}, [], slot_hints={1: _hint(1), 2: _hint(2)}, idle_printers={1, 2})


def _a_offered_on(body):
    return {
        pid
        for group in body["groups"]
        for entry in group["entries"]
        for job in entry["jobs"]
        if job["id"] == 1 and job["can_start"]
        for pid in job["short_only_printer_ids"]
    }


def test_without_b_a_gets_print_anyway_on_p2():
    assert 2 in _a_offered_on(_body(with_b=False))


def test_b_short_only_behind_closed_bundle_keeps_a_print_anyway_on_p2():
    body = _body(with_b=True)
    # B is listed with its Print anyway  ...
    listed_b = [j for g in body["groups"] for e in g["entries"] for j in e["jobs"] if j["id"] == 3]
    assert listed_b and listed_b[0]["can_start"]
    # ... but A must keep its Print anyway on idle P2, where it is short only.
    assert 2 in _a_offered_on(body), body
