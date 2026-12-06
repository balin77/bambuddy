# To-do-Liste: Review-Funde und Upstream (`upstream/dev`)

**Status:** Entwurf, nichts gepostet. Geprüft gegen `upstream/dev` `a9d73ec7f`
(dort gibt es nur die einfache To-do-Liste aus #3622: keine AMS-Bilder, kein
Zuweisen im Eintrag, kein Print anyway in der Liste, keine Prepare-Zeilen,
keine Slot-Hinweise, kein `usePermissionGate`). Die Fixes liegen auf
`wip/todo-review-fixes` (von `farm`).

## Übersicht

| # | Fund | Auf `dev`? | Beleg auf `dev` | Farm-Commit |
|---|------|-----------|-----------------|-------------|
| 1 | Einträge per Index geschlüsselt, offene Picker/Fragen gehen beim Nachladen verloren | teilweise | `frontend/src/components/QueueTodoList.tsx:312-314` (`${entry.kind}-${i}`); auf `dev` geht nur die Refill-Frage verloren | `e5cbc5618` |
| 2 | AMS-Bild springt beim Nachladen auf einen anderen Drucker | nein | – (kein AMS-Bild) | `e5cbc5618` |
| 3 | Slot-Auswahl im PrintModal liegt unter dem To-do-Panel | nein | `PrintModal/SlotPicker.tsx:337` hat `z-[60]`, aber das Panel öffnet auf `dev` kein PrintModal | `546fab1a2` |
| 4 | Print anyway startet einen Modell-Auftrag ohne Drucker bzw. auf dem falschen | nein | `hooks/useStartQueueItem.tsx:29-30` (Print anyway nur in der Queue) | `729bb2859` |
| 5 | Auftrag mit Datei im Papierkorb wirkt wie normale Arbeit bis zum Start | teilweise | `backend/app/services/print_scheduler.py:11677-11705` (Fehler erst beim Start), kein früher Halt in `_check_queue_pass` | `e25daf8da`, `f482ec65b` |
| 6 | Zuweisen einer Spule aus einem anderen Slot legt eine zweite Zuweisung an | teilweise, gewollt | `AssignSpoolModal.tsx:234-261`, `:330-336` (`move:false` als bewusster Notausgang) | `ff5bfdf73` |
| 7 | Veraltete Holds nach Bearbeiten/Verschieben/Start/Löschen; fester Auftrag beim alten Drucker | ja | `print_scheduler.py:2236` (`filament_holds_snapshot`, kein `forget_job`), `services/queue_todo.py:265-266` | `ded0964ec` |
| 8 | Load-Eintrag eines gestagten Auftrags bleibt nach dem Laden stehen | ja | `print_scheduler.py:2269-2290`, `:2902`, Docstring `:2298` | `bb79b5de4` |
| 9 | Prioritätsaufträge werden beim Falten hinter andere sortiert | nein | – (`fold_held_jobs` fehlt) | `fe6bf8c6f` |
| 10 | Liste lädt nach abgelehntem Start bzw. neuer Spule nicht nach | teilweise | `useStartQueueItem.tsx:38-55` (`onError` ohne Invalidate), `hooks/useWebSocket.ts:514-525` | `b026edbec` |
| 11 | Escape in einer Frage schliesst das ganze Panel | ja | `QueueTodoLauncher.tsx:38`, `ConfirmModal.tsx:61-67` | `c8478c229` |
| 12 | Print-anyway-Bestätigung lässt sich doppelt senden | ja | `useStartQueueItem.tsx:83`, `:94` (kein `isLoading`) | `03288875e` |
| 13 | Doppelte Meldung beim Zuweisen, Toast unter dem Handy-Blatt | nein (umgekehrt, siehe X) | – | `586e655a6` |
| 14 | Leer gewordene Liste schliesst einen offenen Dialog | teilweise | `QueueTodoLauncher.tsx:30-32`, `:46` | `a05290649` |
| 15 | Slot-Halter pro Düse falsch erkannt (Zweidüsendrucker) | nein | – | `787594cbc` |
| 16 | Slot-Hinweis schlägt Spule vor, die ein anderer Auftrag braucht | nein | – | `451b41c98` |
| 17 | Drucker-Einträge nennen Aufträge, die der Scheduler nie dorthin schickt | ja | `backend/app/api/routes/print_queue.py:1168-1195` | `06a650be5` |
| 18 | Prepare-Zeile zählt Modell-Auftrag auf mehreren Druckern | nein | – | `98042782e` |
| 19 | Untätiger Drucker ohne Farbe hinter einem belegten versteckt | nein | – (`676927818` nicht auf `dev`) | `8722466a2` |
| 20 | ru/pl/uk: falsche Pluralformen | teilweise | `scripts/check-i18n-parity.mjs:610` lehnt `_few/_many` ab; auf `dev` nur `jobCount`, zählneutral | `174cef44b` |
| 21 | Prioritätszeile „in null h“ | nein | – | `c86568b2f` |
| 22 | Handy-Blatt: Home-Indikator, Scroll-Chaining, `vh` | ja | `QueueTodoLauncher.tsx:75` (`85vh`), `:91` (kein Padding) | `cbbad3a60` |
| 23 | Plate is clear/Refill ignorieren die Ausblend-Option | nein | – (kein `usePermissionGate`) | `eaf418bf8` |
| 24 | Lagerzahl im AMS-Bild zählt unpassende Spulen | nein | – | `c068996bc` |
| X | Toasts der To-do-Aktionen liegen unter dem Panel | ja | `contexts/ToastContext.tsx:335` (`z-[60]`) gegen `QueueTodoLauncher.tsx:70`, `:75` | `7f536667c` (schon auf `farm`) |

Kein eigenes Issue wert: 1, 6, 10, 14, 20 (Randfälle, gewollt oder auf `dev`
ohne sichtbare Wirkung). Vorschlag für Upstream: die Entwürfe 1–6 unten, 7
optional. Alle erst nach Freigabe durch den Nutzer.

---

## Issue-Entwürfe (Englisch, nicht gepostet)

### 1. `[Bug]: To do list: stale "Load filament" entry after a staged job's filament is loaded or the job is edited/moved`

Findings 7 and 8.

**Describe the bug**
- A staged job (manual start) keeps its Load entry after its filament has been loaded, until it is started or removed.
- After editing a waiting job's colour, or moving a pinned job to another printer, `GET /queue/todo` still shows the old colour or the old printer until the next scheduler pass.

**To reproduce**
1. Stage a job that waits for a filament no printer has. Load that filament. Open the To do list: the Load entry is still there.
2. Change the forced colour of a waiting job, or move a pinned job to another printer, and open the list right away: the old colour or printer is listed.

**Expected behavior**
The entry follows the printer's trays, and edits, moves, starts and deletes drop the job's records at once.

**Code**
`print_scheduler.py` `_carry_filament_hold` (l.2269-2290; the docstring at l.2298 notes the limit) and `filament_holds_snapshot` (l.2236). `queue_todo.py` `build_todo` (l.265-266) maps every hold of a pinned job onto its current printer. Possible fix: re-check a carried hold against the trays, a `forget_job()` the queue routes call after commit, and ignore holds recorded for another printer.

### 2. `[Bug]: Escape in a To do panel question closes the whole panel`

Finding 11.

**To reproduce**
Open the To do panel, press Refill on a plate-changer entry (or Start on a staged job that asks "Insufficient filament"), then press Escape.

**Actual / expected**
Both the question and the panel close. Expected: only the question closes.

**Code**
`QueueTodoLauncher.tsx` l.38 closes on every Escape; `ConfirmModal.tsx` l.61-67 also handles it. Possible fix: the panel ignores Escape while a dialog inside it marks itself open (e.g. a `data-todo-modal-open` attribute).

### 3. `[Bug]: "Print anyway" confirmation can send the start twice`

Finding 12.

**To reproduce**
In the "Insufficient filament" or "Filament not loaded" question (Queue page or To do list), click Print anyway twice quickly.

**Actual / expected**
Two start requests are sent; the second usually fails with a "start failed" toast. Expected: the button shows loading and takes one click.

**Code**
`hooks/useStartQueueItem.tsx` l.83 and l.94. `ConfirmModal` already supports `isLoading={startMutation.isPending}`.

### 4. `[Bug]: To do panel on a phone: last buttons under the home indicator, scrolling moves the page`

Finding 22.

**To reproduce**
On a phone with a home indicator (or the installed PWA), open the To do panel with enough entries to scroll.

**Actual / expected**
The last button sits under the home indicator, scrolling past the end scrolls the page behind, and `85vh` ignores the browser bars so the foot can be cut off. Expected: bottom padding of `env(safe-area-inset-bottom)`, `overscroll-contain`, no page scroll while the panel is open, `dvh` units.

**Code**
`QueueTodoLauncher.tsx` l.75 and l.91.

### 5. `[Bug]: Toasts from To do panel actions are hidden under the panel`

Extra finding X.

**To reproduce**
Click Plate is clear or Refill in the To do panel.

**Actual / expected**
The toast renders under the backdrop and the panel; on a phone it is not visible at all. Expected: the toast shows above the panel.

**Code**
`ToastContext.tsx` l.335 (`z-[60]`) against the backdrop `z-[60]` and panel `z-[61]` in `QueueTodoLauncher.tsx` l.70 and l.75.

### 6. `[Bug]: To do list: printer entries list jobs the scheduler would never send to that printer`

Finding 17.

**To reproduce**
Queue a job scheduled for tomorrow on printer A and let A wait for a plate confirmation. The To do list shows "Confirm the plate is clear" for A because of a job that is not due.

The same happens for a pinned job whose creator no longer may use the printer, and for a cross-model job whose only file for that model is in the library trash.

**Expected behavior**
Only jobs the scheduler could send to that printer count.

**Code**
`print_queue.py` `queue_todo` l.1168-1195 builds the printer set with its own rules. Possible fix: reuse `_scheduler._model_job_printer_ids` and the creator scope for pinned jobs, and skip jobs scheduled in the future.

### 7. (optional) `[Bug]: A job whose library file is in the trash looks like normal work until dispatch`

Finding 5.

**Describe the bug**
A pending job (no archive) whose library file was moved to the trash is not held up front. It can still create Load entries for its forced colours, and only fails in `_start_print` (`print_scheduler.py` l.11677-11705) with "…is in the library trash — restore it…".

**Expected behavior**
The scheduler holds it with that reason at once and the To do list shows it, so nobody loads filament for a job that cannot start.
