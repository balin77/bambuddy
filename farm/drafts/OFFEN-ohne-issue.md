# Auf farm gebaut, aber noch ohne eigenes Issue oder ohne PR-Platz

Stand 27. November 2026. Nicht vergessen: Bevor der jeweilige Code upstream geht, braucht er ein Issue (oder einen festen Platz in einem bestehenden PR).

| # | Was | farm-Commits | Upstream-Stand | Wohin |
|---|---|---|---|---|
| 1 | **Print anyway in der To-do-Liste**, je Drucker; ein Modell-Auftrag startet auf genau dem gezeigten Drucker | `e50e7ff05`, `17a801366`, `802d795bb` | #3622 ist gemergt, die To-do-Liste auf dev hat **kein** Print anyway (#3659 nur in der Warteschlange) | eigenes Issue + kleiner PR, oder in #3726 Schritt 1 |
| 2 | **Leerer Slot nach Filament-Ende im pausierten Druck:** wie beim Einsetzen das AMS-Bild mit Ziel-Slot und benötigtem Filament zeigen | (in Arbeit) | Pausierter Druck in der To-do-Liste ist #3648, Bild ist #3726 | als Erweiterung zu #3648 bzw. Folge-PR Resume/Stop; im Issue #3648 oder neuem Issue erwähnen |
| 3 | To-do-Eintrag wurde ~10-mal wiederholt (React-Key), Bild nur einmal | `ac8d7bc3f` | betrifft nur den noch nicht eingereichten #3726-Code | geht mit #3726 Schritt 1 mit, kein eigenes Issue |
| 4 | Slot im To-do-Bild öffnet das Slot-Menü der Druckerkarte statt Knopfreihe | `0d4d48a5a` | nur #3726-Code | in PR-3726.md erwähnen |
| 5 | Modell-Auftrag: To-do-Eintrag zeigt zuerst den freien Drucker; keine Düsen-Beschriftung bei Einzeldüse | `919a15596`, `a24d76643` | nur #3726-Code | in PR-3726.md erwähnen |
| 7 | To-do-Bild: Slot ohne RFID zeigt keinen AMS-Prozentwert mehr (Platzhalter 100 %, wie #3738) | (siehe Commit "To do picture … RFID") | nur #3726-Code | beim Neuaufbau von `feature/queue-todo-ams-picture` mitnehmen |
| 8 | #3725-Tests hatten ein festes Datum (24.11.) und scheitern seit 27.11. | `6d677f27a` (Test `T0` = jetzt) | betrifft auch `feature/notify-idle-waiting-for-filament` | beim Neuaufbau von #3725 mitnehmen, sonst ist die CI rot |
| 9 | Ersatz-Hinweis fehlt für eine knappe Spule im externen Halter (A1 ohne AMS u. a.): Hinweis nutzt (-1, Index), knappe Spule (255, Slot) | Fix auf `feature/queue-todo-slot-hint` (`2324e23bf`) | auf farm seit `57898c4e0` | erledigt, geht mit #3634 |
| 10 | **To do: held jobs of a printer folded into one load entry with distinct slots, spread across printers** (Rest als „N more jobs wait for“, Prepare-Zeilen überspringen beanspruchte Slots) | `bad4ecc5e` | nur farm, baut auf #3726-Code und #3640 | geht mit #3726 Schritt 1 mit |
| 6 | Spulenformular liest `hasPermission` (useAuth) | `338b194ce` | nur farm (Port-Fehler) | kein Issue nötig |
| 11 | **Modell-Auftrag mit erzwungener Farbe: ein freier Drucker ohne die Farbe verschwindet hinter einem beschäftigten mit der Farbe.** Grund nur „Busy: A1 Links“, A1 rechts (frei, ohne Cotton White) fehlt im Grund und in den Holds, darum kein To-do-Eintrag zum Laden. Jetzt: „Waiting for filament: A1 rechts (needs …) | Busy: A1 Links“, Hold und Benachrichtigung einmal beim Wechsel; ein druckender Drucker ohne die Farbe bleibt weiterhin draussen. Ohne Lagerbestand wird nur markiert, nie ausgelassen | `676927818` | upstream-Bug: dev hat denselben Code (`print_scheduler.py`, Zeile `if not printers_busy and not printers_offline and not printers_refused and not printers_plate_empty:` in `_find_idle_printer_for_model`) | eigenes Issue + kleiner PR (Grund-Text und Holds; To-do-Teil mit #3615) |

Ergänzen, sobald der Nutzer weitere Punkte nennt.
