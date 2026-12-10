"""A printer kept free for a job but printing now (a print started outside the queue).

The To do list must not offer "Print anyway" there for that job: the start
answers 409 because the printer prints.
"""

from types import SimpleNamespace
from unittest.mock import patch

from backend.app.api.routes import print_queue as pq
from backend.app.services.print_scheduler import scheduler as _scheduler
from backend.app.services.queue_todo import FilamentHold, TodoFilament, TodoJob, build_todo


def test_no_print_anyway_on_a_kept_printer_that_prints_now():
    status = SimpleNamespace(connected=True, state="RUNNING")
    with (
        patch.object(pq.printer_manager, "get_status", lambda pid: status),
        patch.object(_scheduler, "_taken_printers", frozenset({1})),
        patch.object(_scheduler, "_reserved_for", {1: 7}),
    ):
        printing = pq._printers_not_free_for_start({1: "P1"})
        refused_for_start = 1 in pq._printers_not_free_for_start({1}, 7)
        kept_for = pq._kept_free_for({1})

    short = TodoFilament("PLA", "#FF0000", short=True)
    todo = build_todo(
        [TodoJob(7, "job", frozenset({1}), 1, None, None, False, True)],
        {1: "P1"},
        {7: [FilamentHold(7, 1, None, (short,))]},
        [],
        {},
        [],
        printing=printing,
        kept_for=kept_for,
    )
    job = next(j for g in todo["groups"] for e in g["entries"] for j in e["jobs"])
    offered = 1 in job["short_only_printer_ids"]
    # The list and the start endpoint must agree.
    assert refused_for_start
    assert not offered, "Print anyway offered on a printing printer; /start answers 409"
