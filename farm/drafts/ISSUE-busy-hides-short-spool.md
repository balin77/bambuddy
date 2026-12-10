# Issue draft – A busy printer's short spool hides behind "Busy"

**Status:** draft, not posted. Bug in #3587 (Loaded filament first) together with #3137 / #3725. On farm: `2fc56c26d` (scheduler), `4202790ee` (To do list, farm only: Print anyway in the list is #3831).

---

**Title:** `[Bug]: Loaded filament first: a job whose only spool is too short reads "Busy" while that printer prints`

### Bug Description

With "Loaded filament first" on, a job whose loaded spool is too short waits and says so, but only while the printer with that spool is idle. As soon as that printer starts another job, the job's reason becomes plain `Busy: <printer>`. The short spool is no longer mentioned, the job has no filament hold, and the To do list drops its entry. "Busy" means "starts by itself when the printer is free". It won't: when the printer is free, the spool is still too short and the job waits again.

Real case on my farm (two A1s, "A1 Links" and "A1 rechts"):

- Job "Any A1", one plate of a 3MF, forced colours PLA Cotton White and PLA Sakura Pink.
- Only A1 rechts has Sakura Pink (AMS slot A4). That spool is empty in the inventory (0 g left; the job needs 260 g).
- A1 Links prints without Sakura Pink, so it is out of the reason, as intended.

1. 16:01, A1 rechts idle: `Not enough PLA Sakura Pink on A1 rechts: A4 has 0 g, the job needs 260 g` was sent, and the queue row and To do list showed the short spool. Correct.
2. 16:04, A1 rechts starts another plate of the same file (white and black only).
3. From then on the job reads `Busy: A1 rechts` and has no To do entry, for as long as A1 rechts prints.

### Expected Behavior

A busy printer that has every filament of the job but too little of it is named as a short-spool wait next to its "Busy": `Waiting for filament: A1 rechts (needs more filament) | Busy: A1 rechts`, with its filament hold, so the To do list keeps the load entry. A busy printer with enough filament stays plain "Busy". A printer printing without a forced colour stays out, as today. No second notification when the printer goes from idle to busy: the short spool was already reported.

The same holds for a job pinned to a busy printer: its short spool is checked only once the printer is idle, so it also reads plain "Busy" until then.

### Cause

`_find_idle_printer_for_model` (`backend/app/services/print_scheduler.py` on dev): a printer that is not idle, or is excluded in this pass, is only checked for a missing forced colour and otherwise added to `printers_busy`. The short-spool check (`is_short`, `short_is_missing`) runs for idle candidates only. In the pinned branch of `check_queue`, `if not printer_idle:` holds the job with "Busy" before `_filament_wait_found` is reached.

### Steps to Reproduce

1. Enable "Loaded filament first".
2. Queue an "Any <model>" job whose filament is loaded on one printer only, with less left on the spool than the job needs.
3. While that printer is idle, the job waits for filament (correct).
4. Start another job on that printer.
5. The job now reads `Busy: <printer>` and has no To do entry.

### Printer Model

A1 (any model)

### Bambuddy Version

dev

### Contribution

I would fix this myself, with tests: a small change in the matcher (reuse the existing short-spool helper for busy printers) and the same check in the pinned branch, no migration, no new setting. It runs on my farm.
