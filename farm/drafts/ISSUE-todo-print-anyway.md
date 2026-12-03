# Issue draft – To do list: Print anyway for a job that waits on a short spool

**Status:** draft, not posted. Follow-up to #3659 (fixed by maziggy in `3a38447a6`) and #3615. On farm: `e50e7ff05`, `17a801366`, `802d795bb`.

---

**Title:** `[Feature]: To do list: offer Print anyway for a job that only waits because a spool is short`

### Problem or Use Case

With "Loaded filament first" (#3587), a job whose spool is loaded but too short waits. Since #3659 the queue row offers **Print anyway** for it. The To do list (#3615) shows the same job as "Not enough PLA Lava Red: A2 has 12 g, the job needs 40 g", but has no button. To start it I have to leave the list, find the job in the queue and press Print anyway there.

On my farm this is the most common case: a spool with a little less than the slicer estimate, where I know the print will make it (or I'll swap the spool during the print). The list tells me what is wrong, but not what I can do about it right there.

For a model job ("Any P1S") it is worse: the queue row starts it on whatever printer the scheduler picks, while the To do entry is about one specific printer and its short spool.

### Proposed Solution

- A job in a "Not enough …" entry that waits **only** because spools are short (every filament it waits for is loaded but short, none is missing) gets a **Print anyway** button in its entry.
- The button uses the same confirmation and endpoint as the queue row (#3659), so nothing new on the scheduler side.
- For a model job, the button is offered **per printer**, for the printer the entry or its AMS picture shows, and starts the job **on that printer**.
- Only for users with the queue start permission, as on the queue row.
- `GET /queue/todo`: one additive flag per job (e.g. `short_only`), read from the structured holds, not from the wording of the waiting text.

No new setting, no migration.

### Alternatives Considered

- **Only a link to the queue row.** Works, but on a phone in the farm room it is three taps and a search where one tap does it.
- **Print anyway for every waiting job.** No: a job that misses a filament cannot start, the button would only fail.

### Feature Category

Print Queue / Scheduling

### Priority

Low

### Contribution

I would implement this myself, with tests and translations. It is already running on my farm. It fits on top of #3726 (the AMS picture), so I would send it after that, or as part of it if you prefer.

## Posted as #3831 (2 Dec 2026), assigned to balin77

maziggy, 2 Dec: accepted, after #3726, one at a time. Conditions for the PR:
- Model job: add an optional `printer_id` to the start endpoint. When given, it pins the job to that printer and checks: the printer's scope (as other printer routes), that the printer model matches the job's target model, the review gate and ownership as today, the short-spool check for that printer only. Tests for each.
- `short_only` may be one flag per entry (every filament short) instead of per job.
- Same "Insufficient filament" confirmation as the queue row, no second version.
- The button follows per-printer permissions, not only the global one.
Farm (`17a801366`) starts a model job on the shown printer; check how, and align with the `printer_id` contract above when rebuilding.
