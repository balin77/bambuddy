"""short_only_elsewhere of GET /queue/todo: names only printers the caller sees."""

from backend.app.services.queue_todo import FilamentHold, TodoFilament, TodoJob, build_todo

RED_SHORT = TodoFilament("PLA", "#FF0000", short=True)
BLUE_SHORT = TodoFilament("PLA", "#0000FF", short=True)
GREEN_MISSING = TodoFilament("PETG", "#00FF00")


def _jobs(ids):
    return [
        TodoJob(1, "J", frozenset(ids), None, "x1c", "X1C", False, True),
        TodoJob(2, "K", frozenset(ids), None, "x1c", "X1C", False, True),
    ]


def _listed(todo, job_id):
    return [jb for g in todo["groups"] for e in g["entries"] for jb in e["jobs"] if jb["id"] == job_id]


def test_elsewhere_names_no_printer_the_caller_cannot_see():
    """Holds name X1C-2, but the caller sees only X1C-1: no id, no name of X1C-2."""
    names = {1: "X1C-1"}
    holds = {
        1: [FilamentHold(1, 1, "X1C", (RED_SHORT,)), FilamentHold(1, 2, "X1C", (BLUE_SHORT,))],
        2: [FilamentHold(2, 1, "X1C", (RED_SHORT,)), FilamentHold(2, 2, "X1C", (BLUE_SHORT,))],
    }
    todo = build_todo(_jobs({1}), names, holds, [], {}, [], idle_printers={1}, printing={1}, kept_for={1: 2})
    for jb in _listed(todo, 1):
        assert 2 not in jb["short_only_printer_ids"], jb
        assert all(p["id"] != 2 for p in jb.get("short_only_elsewhere", [])), jb
    assert "X1C-2" not in repr(todo)


def test_baseline_elsewhere_offered_when_all_short():
    names = {1: "X1C-1", 2: "X1C-2"}
    holds = {
        1: [FilamentHold(1, 1, "X1C", (RED_SHORT,)), FilamentHold(1, 2, "X1C", (BLUE_SHORT,))],
        2: [FilamentHold(2, 1, "X1C", (RED_SHORT,)), FilamentHold(2, 2, "X1C", (BLUE_SHORT,))],
    }
    todo = build_todo(_jobs({1, 2}), names, holds, [], {}, [], idle_printers={1, 2}, printing={1}, kept_for={1: 2})
    offered = {pid for jb in _listed(todo, 1) for pid in jb["short_only_printer_ids"]}
    assert offered == {2}, _listed(todo, 1)


def test_job_missing_on_kept_printer_but_short_on_free_one_gets_print_anyway():
    """J misses PETG on X1C-1 (kept for K) and is only short on free X1C-2.

    The start route accepts J bound to X1C-2 with skip_filament_check (it asks
    X1C-2 alone), so the list should offer it there.
    """
    names = {1: "X1C-1", 2: "X1C-2"}
    holds = {
        1: [FilamentHold(1, 1, "X1C", (RED_SHORT, GREEN_MISSING)), FilamentHold(1, 2, "X1C", (BLUE_SHORT,))],
        2: [FilamentHold(2, 1, "X1C", (RED_SHORT,)), FilamentHold(2, 2, "X1C", (BLUE_SHORT,))],
    }
    todo = build_todo(_jobs({1, 2}), names, holds, [], {}, [], idle_printers={1, 2}, printing={1}, kept_for={1: 2})
    listed = _listed(todo, 1)
    offered = {pid for jb in listed for pid in jb["short_only_printer_ids"] if jb["can_start"]}
    assert offered == {2}, todo
