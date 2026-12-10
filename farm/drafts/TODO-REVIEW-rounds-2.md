# To-do-Liste: zweite Review-Serie auf `wip/busy-short-spool`

Anlass: Kurze Spule auf einem beschäftigten Drucker versteckte sich hinter
„Busy“ (Farm, 10.12.2026, Auftrag 259). Fix in `2fc56c26d` (Scheduler) und
`4202790ee` (kein „Print anyway“ auf einem druckenden Drucker). Danach Review
der **ganzen** To-do-Liste in Runden, bis eine Runde nichts Ernstes mehr
findet (höchstens 8 Runden).

Vier unabhängige Reviewer pro Runde: (a) Backend-Korrektheit (Liste gegen
Scheduler), (b) Aktionen und Endpunkte, (c) Frontend-Zustand und UI,
(d) Benachrichtigungen und Wartegründe über viele Durchläufe. Jeder bekam den
Code und seinen Bereich, nicht die früheren Funde. Jeder Fund wurde gegen den
Code und mit einem Test geprüft, bevor er gefixt wurde.

## Runde 1

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) „Print anyway“ auf einem Drucker, den der Scheduler für einen priorisierten Auftrag freihält (oder gerade beansprucht): Folge von `2fc56c26d`, weil dort jetzt ein Kurz-Halt entsteht; der Auftrag wird dorthin gebunden und wartet, solange der andere auf sein Filament wartet, auch wenn ein anderer Drucker frei ist | echt, ernst, gefixt: der Scheduler merkt sich die Drucker, die sein letzter Durchlauf freihielt, beanspruchte oder noch versendet; dort kein „Print anyway“ | `f3313f2e9` |
| (b) `POST /queue/{id}/start?printer_id=…` prüft nicht, ob der Drucker druckt: eine vor dem Druckstart gelesene Liste oder eine offen gelassene „Insufficient filament“-Frage bindet den Auftrag doch dorthin, mit abgeschalteter Filamentprüfung | echt, ernst, gefixt: 409 bei druckendem, freigehaltenem oder beanspruchtem Drucker; Start ohne Drucker (Warteschlange) unverändert | `f3313f2e9` |
| (d) „Filament Out of Stock“ eines Modell-Auftrags kommt bei jedem Wechsel frei/beschäftigt des Druckers ohne die Farbe erneut (nur gegen den gespeicherten Grund geprüft) | echt, ernst (eine Meldung pro Druck), gefixt: über das Gedächtnis pro Auftrag wie im festen Zweig | `32ba938c3` |
| (d) Ohne „Loaded filament first“ dasselbe Flattern bei „Queue Job Waiting“ (seit `676927818` sichtbar, weil der freie Drucker ohne Farbe jetzt genannt wird) | echt, gefixt: derselbe Grund wird pro Auftrag nur einmal gemeldet | `32ba938c3` |
| (a) Modell-übergreifender Auftrag (#671), dessen Varianten alle im Papierkorb liegen, steht in keinem Eintrag (in Runde 2 der ersten Serie als gering notiert) | echt, gefixt: gilt als im Papierkorb, wenn jede Variante es ist; Grund nennt das Wiederherstellen | `3f4bba591` |
| (b) „Plate is clear“, „Refill“ und „Switch on again“ lesen die Liste nach einer Ablehnung nicht neu | echt, gering, gefixt | `7fe3a9bb5` |
| (a) Modell-Auftrag, der in den Eintrag eines festen Auftrags gefaltet wird, verliert seine anderen Drucker und dort „Print anyway“ | bekannte Grenze des Faltens (eine Zeile je Drucker; schon in Runde 1 der ersten Serie als Restlücke notiert); der Eintrag sagt Richtiges, nicht gefixt | – |
| (a) Fester Auftrag hinter einem freigehaltenen Drucker bekommt einen Load-Eintrag | richtig (die Spule ist zu kurz); „Print anyway“ dort jetzt ausgeblendet | `f3313f2e9` |
| (c) Spulen-Picker eines Modell-Eintrags geht verloren, wenn sein niedrigster Auftrag den Eintrag verlässt oder ein älterer dazukommt (Schlüssel nach Auftrags-ID) | gering (Picker neu öffnen); bräuchte eine zusätzliche Eintrags-ID im API, schon in Runde 3 der ersten Serie bewusst so gelassen, nicht gefixt | – |
| (c) Fokus fällt nach „Back“ im Picker auf `<body>` | gering (Barrierefreiheit), nicht gefixt | – |
| (b) „Assign spool“ / „Add spool“ brauchen im UI zusätzlich `filaments:read` (Spoolman-Status) | gering, nur eigene Gruppen, nicht gefixt | – |
| (b) „Print anyway“ fehlt ohne Startrecht ganz statt ausgegraut | gering, nur Anzeige, nicht gefixt | – |
| (d) Neustart, während der Grund „Busy“ zeigt, wiederholt die Filament-Wartemeldung einmal | gering (einmal pro Neustart), nicht gefixt | – |
| (d) Eine zweite Knappheit desselben Filaments für denselben Auftrag wird nicht erneut gemeldet (nur die Leerlaufmeldung nach 5 Minuten) | gering, nicht gefixt | – |
| (d) Plattenmeldung der Warteschlange nach „kurz + Busy“ bleibt aus | gering: „Plate Clear Required“ kommt vom Drucker getrennt | – |
| (c) Stapelung, Escape, Nachladen bei offenen Dialogen, i18n, Typen | geprüft, kein Fund | – |
