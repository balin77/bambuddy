"""A job held only by a short spool behind a closed load entry keeps Print anyway.

Printer 7 (A1 Mini, idle) is full: every AMS slot holds a spool a waiting job
plans, so nothing missing can be placed. Three jobs pinned to it, in queue
order: J1 misses Orange, J2 misses Yellow (does not fit beside J1, the bundle
closes), J3 has every filament loaded but its Red spool is too short. J3 could
be started now with "Print anyway" (it is short-only on an idle printer): it is
listed in the entry, not folded into J1's ``more``.
"""

from backend.app.schemas.print_queue import QueueTodoResponse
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


def _hint():
    slots = tuple(
        PictureSlot(0, i, i, False, False, 5, None, f[0], f[1]) for i, f in enumerate((BLACK, RED, TEAL, PERI))
    )
    external = PictureSlot(255, 0, 254, False, True, None, None)
    return SlotHint(7, "all_needed", picture=(*slots, external), needed=frozenset({0, 1, 2, 3}))


def test_short_only_job_behind_a_closed_bundle_keeps_print_anyway():
    printers = {7: "MiniBobby"}
    jobs = [TodoJob(i, f"job{i}", frozenset({7}), 7, None, None, False, True) for i in (1, 2, 3)]
    holds = {
        1: [FilamentHold(1, 7, None, (TodoFilament("PLA", "#FF8C00", "Orange"),))],
        2: [FilamentHold(2, 7, None, (TodoFilament("PLA", "#F4EE2A", "Yellow"),))],
        3: [
            FilamentHold(
                3,
                7,
                None,
                (TodoFilament(*RED, short=True, short_trays=(ShortTray(0, 1, 5.0),), required_grams=40.0),),
            )
        ],
    }
    body = build_todo(jobs, printers, holds, [], {}, [], slot_hints={7: _hint()}, idle_printers={7})
    QueueTodoResponse.model_validate(body)

    offered = {
        job["id"]
        for group in body["groups"]
        for entry in group["entries"]
        for job in entry["jobs"]
        if job["can_start"] and 7 in job["short_only_printer_ids"]
    }
    # J3 waits only for its short spool on an idle printer: Print anyway must be offered somewhere.
    assert 3 in offered, body


def test_one_free_slot_two_missing_colours_then_a_short_only_job():
    """The everyday shape: one empty AMS slot, two jobs missing a colour each, then a short-only job."""
    printers = {7: "MiniBobby"}
    slots = tuple(PictureSlot(0, i, i, False, False, 5, None, f[0], f[1]) for i, f in enumerate((BLACK, RED, TEAL)))
    empty = PictureSlot(0, 3, 3, False, False, 5, None, empty=True)
    hint = SlotHint(7, "free", picture=(*slots, empty), needed=frozenset({0, 1, 2}))
    jobs = [TodoJob(i, f"job{i}", frozenset({7}), 7, None, None, False, True) for i in (1, 2, 3)]
    holds = {
        1: [FilamentHold(1, 7, None, (TodoFilament("PLA", "#FF8C00", "Orange"),))],
        2: [FilamentHold(2, 7, None, (TodoFilament("PLA", "#F4EE2A", "Yellow"),))],
        3: [
            FilamentHold(
                3, 7, None, (TodoFilament(*RED, short=True, short_trays=(ShortTray(0, 1, 5.0),), required_grams=40.0),)
            )
        ],
    }
    body = build_todo(jobs, printers, holds, [], {}, [], slot_hints={7: hint}, idle_printers={7})
    listed = [job["id"] for group in body["groups"] for entry in group["entries"] for job in entry["jobs"]]
    assert 3 in listed, body


def test_short_only_job_behind_a_closed_bundle_names_its_short_spool():
    """The entry lists the job's short spool as for a job that joined it: the
    operator sees why it waits, not a colour to load."""
    printers = {7: "MiniBobby"}
    jobs = [TodoJob(i, f"job{i}", frozenset({7}), 7, None, None, False, True) for i in (1, 2, 3)]
    holds = {
        1: [FilamentHold(1, 7, None, (TodoFilament("PLA", "#FF8C00", "Orange"),))],
        2: [FilamentHold(2, 7, None, (TodoFilament("PLA", "#F4EE2A", "Yellow"),))],
        3: [
            FilamentHold(
                3,
                7,
                None,
                (TodoFilament(*RED, short=True, short_trays=(ShortTray(0, 1, 5.0),), required_grams=40.0),),
            )
        ],
    }
    slots = tuple(PictureSlot(0, i, i, False, False, 5, None, f[0], f[1]) for i, f in enumerate((BLACK, RED, TEAL)))
    empty = PictureSlot(0, 3, 3, False, False, 5, None, empty=True)
    hint = SlotHint(7, "free", picture=(*slots, empty), needed=frozenset({0, 1, 2}))
    todo = build_todo(jobs, printers, holds, [], {}, [], slot_hints={7: hint}, idle_printers={7})
    (entry,) = [e for g in todo["groups"] for e in g["entries"] if e["kind"] == "load_filament"]
    assert [(f["color_name"], f["short"]) for f in entry["filaments"]] == [("Orange", False), ("Red", True)]
    assert entry["more"]["count"] == 1
