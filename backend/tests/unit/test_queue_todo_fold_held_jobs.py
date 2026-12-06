"""The held jobs of a printer are one load entry, each filament on a slot of its own (#3726, #3640).

The farm state of 1 Dec 2026: seven "Any A1 Mini" jobs (plates 2-8 of one
file), each needing Charcoal Black (loaded in A1) and one other colour, all
held by "Loaded filament first". The only A1 Mini prints from A1 and A2, A3
and A4 hold spools no waiting job needs. The list used to show seven entries,
each proposing A3.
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
    fold_held_jobs,
    priority_state,
)

BLACK = ("PLA", "#000000", "Charcoal Black")
RED = ("PLA", "#C12E1F", "Red")
TEAL = ("PLA", "#3A8E8B", "Arctic Teal")
PERIWINKLE = ("PLA", "#A3B5E0", "Pastel Periwinkle")
COLOURS = [
    ("PLA", "#FF8C00", "Orange"),
    ("PLA", "#F4EE2A", "Yellow"),
    ("PLA", "#E8AFCF", "Sakura Pink"),
    ("PLA", "#39541A", "Forest Green"),
    ("PLA", "#A4D0DF", "Ice Blue"),
    ("PLA", "#B39DDB", "Lavender"),
    ("PLA", "#FFFFFF", "Jade White"),
]
JOB_IDS = list(range(122, 129))


def _slot(tray_id, filament):
    return PictureSlot(0, tray_id, tray_id, False, False, 5, None, filament[0], filament[1])


def _hint(printer_id, running=frozenset(), needed=frozenset()):
    """An A1 Mini with its AMS Lite: Black, Red, Teal, Periwinkle; the external holder empty."""
    picture = tuple(_slot(i, f) for i, f in enumerate((BLACK, RED, TEAL, PERIWINKLE)))
    external = PictureSlot(255, 0, 254, False, True, None, None)
    return SlotHint(
        printer_id, "replaceable", picture=(*picture, external), running=frozenset(running), needed=frozenset(needed)
    )


def _model_jobs(printer_ids):
    return [
        TodoJob(job_id, f"plates.3mf - Plate {i + 2}", frozenset(printer_ids), None, "a1 mini", "A1 Mini", False, True)
        for i, job_id in enumerate(JOB_IDS)
    ]


def _holds(printer_ids):
    return {
        job_id: [FilamentHold(job_id, pid, "A1 Mini", (TodoFilament(*colour, forced=True),)) for pid in printer_ids]
        for job_id, colour in zip(JOB_IDS, COLOURS, strict=True)
    }


def _build(jobs, holds, printers, hints, idle=()):
    body = build_todo(
        jobs, printers, holds, [], {}, [], slot_hints=hints, idle_printers=idle,
        priorities={job.id: priority_state(False, 72) for job in jobs},
    )  # fmt: skip
    QueueTodoResponse.model_validate(body)
    return body


def _entries(body):
    return [e for g in body["groups"] for e in g["entries"] if e["kind"] == "load_filament"]


def _incoming(picture):
    return {
        (s["ams_id"], s["tray_id"]): s["incoming"]["color_name"]
        for u in picture["units"]
        for s in u["slots"]
        if s["incoming"]
    }


def test_seven_model_jobs_on_one_printer_are_one_entry_with_two_slots_and_five_more():
    printers = {7: "MiniBobby"}
    hints = {7: _hint(7, running={0, 1})}
    body = _build(_model_jobs(printers), _holds(printers), printers, hints)

    assert body["count"] == 1
    (entry,) = _entries(body)
    assert [p["id"] for p in entry["printers"]] == [7]
    assert [j["id"] for j in entry["jobs"]] == [122, 123]
    assert [[f["color_name"] for f in j["filaments"]] for j in entry["jobs"]] == [["Orange"], ["Yellow"]]
    assert [f["color_name"] for f in entry["filaments"]] == ["Orange", "Yellow"]
    (picture,) = entry["ams_pictures"]
    assert _incoming(picture) == {(0, 2): "Orange", (0, 3): "Yellow"}
    assert picture["unplaced"] == []
    slots = {(s["ams_id"], s["tray_id"]): s["state"] for u in picture["units"] for s in u["slots"]}
    assert slots[(0, 0)] == slots[(0, 1)] == "locked"
    assert slots[(0, 2)] == slots[(0, 3)] == "out"
    assert entry["more"]["count"] == 5
    assert [f["color_name"] for f in entry["more"]["filaments"]] == [
        "Sakura Pink", "Forest Green", "Ice Blue", "Lavender", "Jade White",
    ]  # fmt: skip
    assert entry["priority"] == "priority_in"


def test_a_job_with_priority_is_folded_before_the_queue_order_and_names_the_entry_priority():
    printers = {7: "MiniBobby"}
    jobs = _model_jobs(printers)
    hints = {7: _hint(7, running={0, 1})}
    priorities = {job.id: priority_state(False, 72) for job in jobs}
    priorities[JOB_IDS[-1]] = priority_state(True, None)
    body = build_todo(jobs, printers, _holds(printers), [], {}, [], slot_hints=hints, priorities=priorities)

    (entry,) = _entries(body)
    # The last job of the queue holds the printer's reservation: it must not fall into "more".
    assert [j["id"] for j in entry["jobs"]] == [JOB_IDS[-1], 122]
    assert entry["priority"] == "has_priority"
    assert entry["more"]["count"] == 5


def test_a_filament_two_jobs_need_is_loaded_once():
    printers = {7: "MiniBobby"}
    jobs = _model_jobs(printers)[:3]
    orange = (TodoFilament(*COLOURS[0], forced=True),)
    holds = {
        122: [FilamentHold(122, 7, "A1 Mini", orange)],
        123: [FilamentHold(123, 7, "A1 Mini", orange)],
        124: [FilamentHold(124, 7, "A1 Mini", (TodoFilament(*COLOURS[1], forced=True),))],
    }
    body = _build(jobs, holds, printers, {7: _hint(7, running={0, 1})})

    (entry,) = _entries(body)
    assert [j["id"] for j in entry["jobs"]] == [122, 123, 124]
    assert [f["color_name"] for f in entry["filaments"]] == ["Orange", "Yellow"]
    assert entry["more"] is None


def test_a_slot_a_nearer_job_needs_is_never_taken():
    printers = {7: "MiniBobby"}
    # A4 is planned by another waiting job: only A3 can take a colour.
    hints = {7: _hint(7, running={0, 1}, needed={3})}
    body = _build(_model_jobs(printers), _holds(printers), printers, hints)

    (entry,) = _entries(body)
    assert [j["id"] for j in entry["jobs"]] == [122]
    assert _incoming(entry["ams_pictures"][0]) == {(0, 2): "Orange"}
    assert entry["more"]["count"] == 6


def test_two_idle_printers_share_the_jobs_and_no_job_is_listed_twice():
    printers = {7: "MiniBobby", 8: "MiniAlice"}
    hints = {7: _hint(7, needed={0}), 8: _hint(8, needed={0})}
    body = _build(_model_jobs(printers), _holds(printers), printers, hints, idle={7, 8})

    entries = _entries(body)
    assert body["count"] == len(entries) == 2
    by_printer = {e["printers"][0]["id"]: e for e in entries}
    assert all(len(e["printers"]) == 1 for e in entries)
    # Round robin in queue order: each printer takes three colours (A2, A3, A4).
    assert [j["id"] for j in by_printer[7]["jobs"]] == [122, 124, 126]
    assert [j["id"] for j in by_printer[8]["jobs"]] == [123, 125, 127]
    listed = [j["id"] for e in entries for j in e["jobs"]]
    assert len(listed) == len(set(listed))
    # The seventh waits behind one of them, and only there.
    assert sorted((e["more"] or {}).get("count", 0) for e in entries) == [0, 1]
    for entry in entries:
        # No picture of the other printer: it has an entry of its own.
        assert [p["printer_id"] for p in entry["ams_pictures"]] == [entry["printers"][0]["id"]]
        incoming = _incoming(entry["ams_pictures"][0])
        assert len(incoming) == len(set(incoming.values())) == 3


def test_one_model_job_keeps_its_other_printers():
    printers = {7: "MiniBobby", 8: "MiniAlice"}
    jobs = _model_jobs(printers)[:1]
    hints = {7: _hint(7, needed={0}), 8: _hint(8, needed={0})}
    body = _build(jobs, _holds(printers), printers, hints, idle={7, 8})

    (entry,) = _entries(body)
    assert [p["id"] for p in entry["printers"]] == [7, 8]
    assert sorted(p["printer_id"] for p in entry["ams_pictures"]) == [7, 8]
    assert entry["more"] is None


def test_pinned_jobs_stay_on_their_printer_and_fold_into_one_entry():
    printers = {7: "MiniBobby"}
    jobs = [TodoJob(job_id, f"pinned {job_id}", frozenset({7}), 7, None, None, False, True) for job_id in JOB_IDS[:3]]
    holds = {
        job_id: [FilamentHold(job_id, 7, None, (TodoFilament(*colour, forced=True),))]
        for job_id, colour in zip(JOB_IDS[:3], COLOURS, strict=False)
    }
    body = _build(jobs, holds, printers, {7: _hint(7, running={0, 1})})

    assert body["count"] == 1
    (group,) = body["groups"]
    assert group["printer_id"] == 7
    (entry,) = _entries(body)
    assert [j["id"] for j in entry["jobs"]] == [122, 123]
    assert _incoming(entry["ams_picture"]) == {(0, 2): "Orange", (0, 3): "Yellow"}
    assert entry["more"]["count"] == 1
    assert [f["color_name"] for f in entry["more"]["filaments"]] == ["Sakura Pink"]


def test_a_short_spool_folds_into_the_entry_and_keeps_print_anyway():
    printers = {7: "MiniBobby"}
    jobs = [TodoJob(job_id, f"pinned {job_id}", frozenset({7}), 7, None, None, False, True) for job_id in JOB_IDS[:2]]
    short = TodoFilament(*TEAL, short=True, short_trays=(ShortTray(0, 2, 98.0),), required_grams=120.0)
    holds = {
        122: [FilamentHold(122, 7, None, (short,))],
        123: [FilamentHold(123, 7, None, (TodoFilament(*COLOURS[0], forced=True),))],
    }
    body = _build(jobs, holds, printers, {7: _hint(7, running={0, 1})})

    (entry,) = _entries(body)
    assert [j["id"] for j in entry["jobs"]] == [122, 123]
    assert entry["jobs"][0]["short_only"] is True
    assert entry["jobs"][0]["short_only_printer_ids"] == [7]
    assert entry["jobs"][1]["short_only"] is False
    # The short Teal goes back into A3, the Orange into A4.
    assert _incoming(entry["ams_picture"]) == {(0, 2): "Arctic Teal", (0, 3): "Orange"}


def test_fold_held_jobs_without_a_hint_takes_every_job():
    printers = {7: "MiniBobby"}
    bundles, held = fold_held_jobs(_model_jobs(printers), _holds(printers), printers, {})

    assert [job.id for job, _f in bundles[7].jobs] == JOB_IDS
    assert set(held) == set(JOB_IDS)
