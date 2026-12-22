"""What each tray held while a print ran, for the runout picture of the To do list.

A runout asks for the filament to put back. The file's colour (or the queue
job's override) is not always what the print used: the matcher may have put a
slot on a spool of another colour, the trays may have been picked by hand, or
the print was not started from the queue at all. The tray itself may already
report nothing once it ran out. So the last filament each tray reported while
the print ran is kept here, per printer, and forgotten when the printer is no
longer printing. Memory only: after a restart the picture falls back to the
file and the job, as before.
"""

from __future__ import annotations

import logging

from backend.app.services.queue_todo import TodoFilament, normalize_hex

logger = logging.getLogger(__name__)

# The states of a print that is on its way; any other state ends it.
_PRINTING_STATES = frozenset({"PREPARE", "SLICING", "RUNNING", "PAUSE"})

_loaded: dict[int, dict[int, TodoFilament]] = {}


def observe(printer_id: int, state) -> None:
    """Note what the trays of ``printer_id`` hold while it prints; forget it otherwise."""
    if getattr(state, "state", None) not in _PRINTING_STATES:
        _loaded.pop(printer_id, None)
        return
    from backend.app.services.print_scheduler import _picture_slots

    trays = _loaded.setdefault(printer_id, {})
    for slot in _picture_slots(state):
        if slot.loaded:
            trays[slot.global_tray_id] = TodoFilament(
                slot.type.upper(), normalize_hex(slot.color), tray_info_idx=slot.tray_info_idx
            )


def loaded_during_print(printer_id: int) -> dict[int, TodoFilament]:
    """The last filament each tray reported during the running print, by global tray id."""
    return dict(_loaded.get(printer_id, {}))


def forget(printer_id: int | None = None) -> None:
    """Drop what was noted, for one printer or all (tests)."""
    if printer_id is None:
        _loaded.clear()
    else:
        _loaded.pop(printer_id, None)
