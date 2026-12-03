# Issue draft – To do list: one load entry per printer, each filament in its own slot

**Status:** draft, not posted. Follow-up to #3615, #3634, #3640, #3726. On farm: `bad4ecc5e` (1 Dec 2026).

---

**Title:** `[Feature]: To do list: one "Load filament" entry per printer that gives each filament its own slot, and spreads jobs over printers`

### Problem or Use Case

I queued one multi-plate file for "Any A1 Mini": seven plates, each needs black (loaded) and one other colour (orange, yellow, pink, green, …). With "Loaded filament first" (#3587) all seven wait for filament.

The To do list then shows **seven** entries "Load filament on A1 Mini", one colour each, and **every one of them says the same slot**: replace A3. Each entry works out its slot on its own, so they all pick the same free or replaceable slot. Following the list, I would load orange into A3, then take it out again for yellow.

The same happens across printers: with two idle printers of the model, the entries can all point to the same printer with different colours, while the other printer stands idle.

The Prepare lines (#3640) already avoid this for the next jobs (each gets its own slot), but they only cover jobs that do not wait yet.

### Proposed Solution

- The jobs that wait for filament on one printer become **one** "Load filament" entry for that printer, in queue order.
- Each filament in it gets **its own slot**, with the same slot logic as the Prepare lines: never a slot a nearer job uses, a filament two jobs need is listed once. One picture (#3726) shows them all.
- The entry takes only as many jobs as fit into the free or replaceable slots. The jobs after that are one quiet line under it: "5 more jobs wait for: PLA Sakura Pink, PLA Forest Green, …". They are not entries and do not count in the badge.
- A model job is spread over the printers that could take it (idle ones first, fewest spools to take out), each printer with its own entry. A job is in one entry only. A pinned job stays on its printer.
- Example from my farm, A1 Mini with A1/A2 in use, A3 short, A4 not needed:

```
Any A1 Mini
  Load filament on A1 Mini        priority in 72 h
    Spinners plate 2  ● PLA Sunrise Orange   → A3
    Spinners plate 3  ● PLA Savannah Yellow  → A4
  5 more jobs wait for: ● Sakura Pink ● Forest Green ● Pastel Ice ● Lavender Purple ● Cotton White
```

- `GET /queue/todo`: additive only (`filaments` per job of an entry, `more: {count, filaments}` on the entry). No new setting, no migration, the scheduler's decisions do not change.

### Alternatives Considered

- **Keep one entry per job, but reserve slots between them.** Seven entries for one printer is still noise; the person in front of the printer wants one list of what to put where.
- **Show only the first job.** Then I load one spool, wait for the print, come back for the next. Loading two at once is the point.

### Feature Category

Print Queue / Scheduling

### Priority

Medium

### Contribution

I would implement this myself, with tests, translations and the wiki update. It is running on my farm. It builds on #3726 (the AMS picture), so it would come after that PR.

## Posted as #3830 (2 Dec 2026), assigned to balin77

maziggy, 2 Dec: accepted, after #3726 and #3640, one at a time. Conditions for the PR:
- The slot choice must be ONE shared helper used by the Prepare lines (#3640) and this, not a second copy.
- A model job may only be spread over printers the scheduler would use for it (the printers in its holds), never one it would skip. A pinned job stays on its printer.
- Tests that pin both: what the list suggests for a printer is what the scheduler would dispatch there.
- Jobs in the "N more jobs wait for" line drop out of the badge, but the queue keeps showing them as waiting.
- He notes dev names no slot yet, so the "every entry says A3" part comes from #3726/#3640; fine to fix it here.
Check farm `bad4ecc5e` against these before the rebuild (farm spreads over idle candidate printers; verify it only uses printers from the job's holds).
