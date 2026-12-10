# Übergabe: To-do-Review, Stand nach Runde 11 (10.12.2026)

Branch `wip/busy-short-spool` (von `farm`). Protokoll der Runden: `farm/drafts/TODO-REVIEW-rounds-2.md`
(Runden 1–10 eingetragen; Runde 11 steht hier). Review-Brief lag nur im Scratchpad der Sitzung.

## Runde 11 (Reviewer AO–AR)

| Fund | Bewertung | Stand |
|------|-----------|-------|
| Fester Auftrag, Datei während derselben Plattenwartezeit zweimal im Papierkorb: zweites Mal nicht gemeldet | echt, ernst | **gefixt** (Commit „End a restored file's trash ask …“, Test `test_scheduler_told_asks_retrash_pinned.py`) |
| „Print anyway“ druckt mit der alten gespeicherten Slot-Zuordnung statt der, nach der gefragt wurde (AO und AP unabhängig). Ursache: `_ensure_ams_mapping` (`print_scheduler.py` ~7161) kehrt bei `skip_filament_check` sofort zurück, vor der Passprüfung (`_stored_mapping_conflict`). Seit `d675c8ead`/`e3a7bf628` fragt Start nach `_planned_mapping`, der Versand nimmt aber die gespeicherte | echt, ernst, **offen** | Fehlschlagende Tests in `farm/drafts/round11-tests/` (zurück nach `backend/tests/integration/`, umbenennen, Docstrings ohne „Review“). Fix-Vorschlag: in `_ensure_ams_mapping` den Skip erst nach der Passprüfung greifen lassen (Skip deckt knappe/fehlende Spule, nicht falschen Filamenttyp), oder beim Start mit Skip die geplante Zuordnung speichern. Danach Upstream-Tests zu #2799 und `test_print_queue_api.py` laufen lassen |
| Vorgemerkter Auftrag wird beim Start schon während des Drucks nach Spulen gefragt; „Print anyway“ gilt dann für den späteren Stand | gering | offen |
| Modell-Auftrag mit gespeicherter Zuordnung, gebunden per Start: Frage nennt evtl. anderen Slot (gleiche Ursache wie oben) | gering | offen |
| Modell-Auftrag gebunden per „Print anyway“, gebundener Drucker hat einen Typ nicht: knappe Spule dort nicht genannt (nur bei Wettlauf erreichbar) | gering | offen |
| Start: `compute_deficit_for_queue_item` (gespeicherte Zuordnung) ohne try/except, Fehler gibt 500 statt Rückfrage | gering | offen |
| Kombinierter Dialog: zweimal „Print anyway“ im Text, „assigned spool“ passt nicht ganz | gering, nur Text | offen |
| Plattenmeldung wiederholt nach Löschen/Verschieben des meldenden Auftrags; Kopien einer Papierkorb-Datei hängen an der Reihenfolge | gering, älter | offen |

Frontend-Reviewer (AQ): nichts Ernstes.

## Nächste Schritte

1. Offenen ernsten Fund (Print anyway / gespeicherte Zuordnung) fixen, Tests aus `round11-tests/` zuerst rot zeigen (`git stash push -q <pfad>` / `pop`).
2. Breite Backend-Auswahl und Frontend laufen lassen; Runde 11 ins Protokoll übertragen.
3. Runde 12, bis eine Runde nichts Ernstes findet.
4. Am Schluss: volle Suiten (Fehler gegen `farm` vergleichen), deutscher Abschlussbericht (Branch/Head, Commits, Runden, Tests, Upstream `dev` hat den Fehler auch, Deploy: keine Migrationen, geänderte Meldungen, neue 409 beim Start, Überschrift „Any <Modell>“).

Regeln: nur `wip/busy-short-spool` pushen; Autor/Committer Raphael; keine AI-Hinweise; vor jedem Push
`git log origin/farm..HEAD --format='%an %ae %cn %ce%n%B' | grep -i -E "claude|anthropic"` muss leer sein.
