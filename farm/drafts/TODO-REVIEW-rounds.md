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

## Runde 2

| Fund | Bewertung | Commit |
|------|-----------|--------|
| Offener Spulen-Picker friert die ganze Liste ein (Folge des Runde-1-Fixes): „Stop“ auf einem veralteten „Print paused“-Eintrag kann den nächsten Druck stoppen | echt, ernst, gefixt: nur Dialoge, die das Panel abdecken, halten die Liste noch an | `0d0cccd94` |
| Escape in einem Dialog/Menü über dem Picker schliesst auch den Picker | echt, gefixt | `fc3706ee0` |
| Bearbeiteter Auftrag verschwindet 30–60 s aus der Liste; Liste nach Zuweisen/neuer Spule bis 30 s veraltet | echt, gefixt mit einem Wecksignal für den Scheduler (`wake()`) nach Bearbeiten, Start, Löschen, Spule anlegen/zuweisen/entfernen, Slot einrichten | `89fcb31d7` |
| Load-Eintrag eines gestagten festen Auftrags kommt nach Laden und Wieder-Entladen nie zurück | echt, gefixt | `54ec2c5b6` |
| „Not enough …“ bleibt nach Zuweisen einer vollen Spule stehen (Inventar nicht in der Signatur) | echt, gefixt (Spoolman: nur Zuweisungen, nicht Gewichte) | `3f4431392` |
| „(no stock)“ und Add spool bleiben nach dem Anlegen der Spule | echt, gefixt (Route löscht den Hinweis, sobald frisch gezählt Bestand da ist) | `fa5a6f164` |
| Gestagter Auftrag mit Datei im Papierkorb speist die Meldung „Drucker wartet auf Filament“ | echt, gering, gefixt | `e6bbf89c3` |
| Toasts unter Dialogen im Panel | falsch: keine Portale, Toasts liegen darüber | – |
| Doppelte Prepare-Zeile für Modell-Auftrag auf mehreren Druckern | gewollt (Runde 1), nicht gefixt | – |
| Modell-Auftrag mit allen Varianten im Papierkorb ohne eigenen Eintrag; Toasts verdecken auf kleinen Handys den Kopf; seltene Fälle ohne Rückmeldung | gering, nicht gefixt | – |

## Runde 3

| Fund | Bewertung | Commit |
|------|-----------|--------|
| Gestagter Auftrag verliert „(no stock)“ ab dem zweiten Durchlauf (Folge des Neu-Lesens aus Runde 1) | echt, gefixt: Neu-Lesen markiert den Bestand wie der ursprüngliche Schreiber | `a90b1d4f1` |
| Neu-Lesen ignoriert das gespeicherte AMS-Mapping des Auftrags | echt, gefixt | `6e2c2054d` |
| Wecksignal bindet sich an eine einzige Event-Schleife | echt, gefixt (Event in `run()`) | `f88f8e2ff` |
| Wecken nach Zuweisen/Slot einrichten kommt vor dem Tray-Bericht des Druckers | echt, gefixt (zweites Wecken nach 3 s) | `9a126a2fe` |
| Edit job öffnet einen veralteten Auftrag (Speichern überschreibt eine neuere Änderung); neue Aufträge ohne Edit-Knopf bis 60 s | echt, gefixt: Edit/Move lesen den Auftrag frisch | `46decc6d5` |
| Offener Picker kann einer Spule einen Slot zuweisen, der inzwischen vom laufenden Druck benutzt wird | echt, gefixt | `3c484be8b` |
| „Stop print?“ auf veraltetem „Print paused“ stoppt einen inzwischen laufenden Druck | echt, gefixt: Frage schliesst sich, wenn der Drucker nicht mehr pausiert, Bestätigung prüft erneut | `b5b466741` |
| Escape im Slot-Einrichtungsdialog schliesst auch den Picker darunter | echt, gefixt | `aadc48656` |
| Zwei offene Picker teilen sich eine Checkbox-ID | echt, gefixt | `bea54237b` |
| Picker eines Modell-Eintrags geht verloren, wenn sein erster Auftrag den Eintrag verlässt | bewusst: der Eintrag ist dann ein anderer; ein Schlüssel nach Position könnte den Picker dem falschen Eintrag geben | – |
| Spoolman-Gewicht nicht in der Signatur; Bestandszählung ohne Variante; Startfrage nach geleerter Liste; Escape bei Tab und Panel gleichzeitig | gering oder gewollt, nicht gefixt | – |
| Toasts unter Dialogen im Panel | falsch (dritte Meldung): Panel `fixed z-[61]` bildet einen Stapelkontext | – |

## Runde 4

| Fund | Bewertung | Commit |
|------|-----------|--------|
| Modell-übergreifender Auftrag (#671) wird wegen einer einzigen Alternative im Papierkorb nie mehr gedruckt (Folge des Papierkorb-Halts aus F5) | echt, ernst, gefixt | `17cef39a1` |
| Farb-Rückfrage im Picker verschwindet bei einem Nachladen unbeantwortet | echt, gefixt | `69d4ad279` |
| Add spool / New spool prüfen `inventory:create`, der Server verlangt `inventory:update` (schon auf `farm`) | echt, gefixt | `2fae25818` |
| „Stop“ lässt sich während der Statusprüfung ein zweites Mal bestätigen | echt, gefixt | `f373bb8da` |
| Abgebrochener Stop (Druck läuft wieder) ohne Rückmeldung | echt, gefixt (Hinweis-Toast, neuer Schlüssel in 16 Sprachen) | `d35ddf85a` |
| Slot-Einrichtung bei inzwischen gesperrtem Slot | wie auf der Druckerkarte, nicht gefixt | – |
| Escape schliesst mehrere offene Picker; Slot-Menü hält die Liste; Configure nach früherem Ladefehler; Edit ohne Meldung, wenn der Auftrag weg ist; Bestandszählung ohne Variante; häufigeres Neu-Lesen während eines Drucks | gering, nicht gefixt | – |

## Runde 5 (letzte erlaubte Runde)

| Fund | Bewertung | Commit |
|------|-----------|--------|
| Startfrage, die nach dem Leeren der Liste beantwortet wird, bleibt unsichtbar und erscheint später über anderen Einträgen für den alten Auftrag (Folge des `empty`-Props aus Runde 1) | echt, gefixt | `f4c3c42ff` |
| „no stock“ wurde nach der Bildzählung (ohne Variante) gelöscht, der Scheduler setzt es pro Variante (Folge von `fa5a6f164`) | echt, gefixt: gelöscht wird nur nach der Zählung des Schedulers | `10c0fa64f` |
| Slot-Einrichtung schliesst wegen eines alten Fehlers im Drucker-Cache sofort | echt, gefixt | `f4c3c42ff` |
| Gepinnter Drucker eines Modell-Eintrags fällt weg, der gezeigte wird nicht neu gepinnt | echt, gefixt | `f4c3c42ff` |
| Ein Escape schliesst alle offenen Picker | echt, gering, gefixt (nur der Picker mit dem Fokus schliesst) | `5bf2222d7` |
| Picker im To-do-Tab schliesst mit dem Panel; „Show all spools“ verschiebt eine Spule aus dem Slot eines druckenden Druckers | gering, nicht gefixt | – |

Runde 5 hat noch echte Funde ergeben; ihre Fixes sind mit Tests belegt, aber
nach dem Limit von 5 Runden nicht erneut reviewt worden.
