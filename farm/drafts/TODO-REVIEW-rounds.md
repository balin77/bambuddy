# To-do-Liste: Review-Runden auf `wip/todo-review-fixes`

Drei unabhängige Reviewer pro Runde: (1) Backend `/queue/todo` gegen den
Scheduler, (2) Aktionen und Endpunkte, (3) Frontend-Zustand, Dialoge, Handy,
i18n. Jeder Fund wurde gegen den Code geprüft, bevor er gefixt wurde.

## Runde 1

| Fund | Bewertung | Commit |
|------|-----------|--------|
| Gestagter Auftrag verliert seinen Filament-Halt für immer nach Bearbeiten (`forget_job` liess `_rebuild_tried` stehen); von zwei Reviewern gemeldet | echt, gefixt | `a305d7f96` |
| Modell-Auftrag auf mehreren Druckern: Prepare-Zeile bot den Slot an, den der Load-Eintrag füllt | echt, gefixt (Doppelnennung eines Filaments bleibt bewusst möglich) | `a3c2238f9` |
| Papierkorb überschreibt Grund und Halt eines gestagten Auftrags (#2799) | echt, gefixt | `b1f75b92d` |
| Drucker, der in diesem Durchlauf gerade einen Auftrag bekommt, wird als „Farbe laden“ genannt | echt, gefixt | `f8a9591b5` |
| Print anyway fehlt für einen weiteren Drucker eines Modell-Auftrags | echt, gefixt (Restlücke: Drucker ohne AMS-Bild bekommt keinen Knopf, weil der Payload keinen Namen hat) | `7f8dc145d` |
| Abgelehnte Bestätigung (404/400/409) liess die Frage offen | echt, gefixt | `f4daceb45` |
| Add spool / Edit job öffnen sich später von selbst; Move für ungebundene Modell-Aufträge | echt, gefixt | `0d2517ab5` |
| Offener Dialog/Picker verschwindet, wenn ein Nachladen nur seinen Eintrag ändert; Queue-Seite ohne Hold-back; Marker ohne sichtbaren Dialog; Marker-Suche im ganzen Dokument; 12-px-Lücke; leerer Tab; Scan-Fehler nach „Back“; Start-Knopf ignoriert Ausblend-Option | echt, gefixt (Liste bleibt eingefroren, solange ein Dialog oder Picker offen ist) | `0478be16f` |
| Eintrag zeigt nach Zuweisen/Laden bis zu 30 s den alten Stand | wie auf `farm` (Scheduler-Takt), nicht gefixt | – |
| Toast unter Dialogen im Panel | falsch: Dialoge sind nicht portaliert, der Toast liegt darüber | – |
| Kleinere: Hint-Memo eines laufenden Durchlaufs, Kurz-Spule nach Gewichtsänderung, Trocknung/Warmhalten zählen gelöschte Dateien, `pickedPrinter` bleibt, Logik-Grenzen in `_rebuild_filament_hold` | gering oder dokumentierte Grenze, nicht gefixt | – |
