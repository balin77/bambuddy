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

## Runde 2

Nach `1ad28094d`. Reviewer E–H, gleiche vier Bereiche.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Der für einen priorisierten Auftrag freigehaltene Drucker galt auch für **diesen** Auftrag als belegt: kein „Print anyway“, Start dort 409 (Folge von `f3313f2e9`) | echt, ernst, gefixt: der Scheduler merkt sich, für welchen Auftrag er den Drucker freihält; frei nur für diesen | `48f2ea0a2` |
| (c) Warteschlangen-Seite bot „Print anyway“ an, wenn der knappe Drucker druckt (Grund jetzt „… (needs more filament) \| Busy: …“); Start ohne Drucker und ohne Filamentprüfung (Folge von `2fc56c26d`) | echt, ernst, gefixt in `isShortFilamentWaitingReason` | `0ce85257f` |
| (d) Mehrere feste Aufträge auf einem Drucker: eine Platte zum Bestätigen = eine „Queue Job Waiting“ pro Auftrag (schon upstream) | echt, ernst (Meldungsflut), gefixt: einmal pro Drucker und Grund je Durchlauf | `095f02f3b` |
| (d) Zwei Drucker ohne die verlangte Farbe stehen abwechselnd still: jede Runde eine neue Meldung, weil der Grund einen anderen Drucker nennt (Grenze von `32ba938c3`) | echt, ernst, gefixt: verglichen wird, was der Grund verlangt, ohne Druckernamen, Busy und Vorrang-Zusatz | `095f02f3b` |
| (d) Nach „kurz + Busy“ (fester Auftrag) blieben Plattenbestätigung und „Offline, no Auto On smart plug“ stumm, weil der Grund als „fragt schon“ galt (Folge von `2fc56c26d`) | echt, ernst, gefixt: ohne den Filamentteil zählt dieser Grund als nur beschäftigt | `095f02f3b` |
| (b) Start auf gewähltem Drucker konnte einen inzwischen beanspruchten Versand überschreiben (Zeile nennt A, Upload geht an B) | echt, selten, ernst (#2615), gefixt: Dispatch-Anspruch direkt vor dem Schreiben neu gelesen, 409 | `9623fbc4b` |
| (b) „Plate is clear“ und „Refill“ wecken den Scheduler nicht (bis 30 s Stillstand, Liste sagt „nichts zu tun“) | gering, eindeutig, gefixt | `9400eaac4` |
| (b) Abgelehntes Resume/Stop eines pausierten Drucks liest die Liste nicht neu | gering, gefixt (wie `7fe3a9bb5`) | `3775321af` |
| (d) Auftrag im Papierkorb → wiederhergestellt, dann fehlende Farbe: nicht gemeldet (fragt → fragt) | gering, bestehende Regel, nicht gefixt | – |
| (d) Zweite knappe Farbe desselben Auftrags (`saved_shows`) und „has priority“ während Busy nicht eigens gemeldet | gering, nicht gefixt | – |
| (b) Stop ohne `printers:read` prüft nicht, ob der Druck noch pausiert | gering (seltene Rechte-Kombination, Druckerkarte gleich), nicht gefixt | – |
| (b) Edit/Move eines inzwischen gestarteten Auftrags tut ohne Hinweis nichts | gering, nicht gefixt | – |
| (c) Fehler-Toasts (z-62) liegen unter Panel-Dialogen (z-70) | gering, nicht gefixt | – |
| (a) Freigehaltener Drucker: Menge wird bei `forget_job` nicht geleert; Modell-Eintrag kann einen anderen Drucker nennen | gering (nächster Durchlauf korrigiert), nicht gefixt | – |

Nebenbei: `test_the_list_offers_print_anyway_on_the_short_printer` schlug auch
auf `origin/farm` fehl, seit `bad4ecc5e` (Falten in einen Load-Eintrag);
Test angepasst (`752d3eda4`).

## Runde 3

Nach `752d3eda4`. Reviewer I–L.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (c) Warteschlangen-Seite: „Print anyway“ trotz druckendem knappem Drucker, sobald der Grund auf „· priority in N h“ / „· has priority“ endet, bei Aufträgen mit Modell-Alternativen (#671, je nach Reihenfolge) und bei „A (drying)“ (Lücke in `0ce85257f`) | echt, ernst, gefixt: Zusatz vorher abgetrennt, je Modell getrennt gelesen, „A (…)“ gilt als A | `e8606f718` |
| (b) Ein per „Print anyway“ an einen Drucker gebundener Modell-Auftrag (Drucker und Modell gesetzt): jedes PATCH ohne diese Felder gibt 400, und „Edit job“ öffnet ihn als „Any …“ und löst beim Speichern die Bindung samt „Print anyway“ (seit `17a801366`, nur farm) | echt, ernst, gefixt: PATCH ohne die beiden Felder behält die Bindung, der Dialog öffnet den Auftrag auf seinem Drucker | `ae738b20d` |
| (d) Grund ohne Meldung (Tür-Interlock, Filament-Wartegrund mit eigener Meldung) galt als „fragt schon“: danach Plattenbestätigung bzw. „Offline, no Auto On smart plug“ nie gemeldet (`was_asking`, schon upstream) | echt, ernst, gefixt: solche Gründe werden pro Auftrag als still gemerkt | `1c070c20a` |
| (d) Neuer Auftrag hinter einem schon gemeldeten Plattenhalt meldet die Platte erneut | gering, eindeutig, gefixt | `1c070c20a` |
| (a) Freigehaltener Drucker, auf dem seit dem letzten Durchlauf ein Druck außerhalb der Warteschlange läuft: Liste bietet „Print anyway“ für den Auftrag, Start sagt 409 | echt, kurzes Fenster, gefixt: nur nicht druckende freigehaltene Drucker gelten für ihren Auftrag als frei | `fa9244dac` |
| (a) Knappe Spule eines festen Auftrags verschwindet aus der Liste, solange die Platte auf Bestätigung wartet (Modell-Auftrag behält sie) | echt, ernst (Information fehlt beim Gang zum Drucker), gefixt: Halt und Spulen-Meldung bleiben, Grund bleibt „Waiting for plate confirmation“ | `365aa07ce` |
| (a) `forget_job` gab den für den Auftrag freigehaltenen Drucker erst im nächsten Durchlauf frei | gering, gefixt | `365aa07ce` |
| (d) Dieselbe Spule desselben Auftrags wird nach einem Wechsel erneut knapp: keine zweite Sofortmeldung | gering: so festgelegt in #3725 (einmal pro Auftrag); die Leerlauf-Meldung nach 5 Minuten greift | – |
| (d) Modell-Auftrag: dieselbe Forderung (z. B. „Offline, no Auto On smart plug“) nach einer Busy-Phase nicht erneut gemeldet | Abwägung aus `32ba938c3`/`095f02f3b` (sonst Meldungsflut bei abwechselnden Druckern); fester Zweig meldet Wiederholungen; nicht geändert, dem Nutzer vorgelegt | – |
| (d) Nach Neustart in einer Busy-Phase wird die Filament-Wartemeldung eines Modell-Auftrags einmal wiederholt | gering (einmal pro Neustart), nicht gefixt | – |
| (b) Start weckt den Scheduler nicht | Fehlalarm: `_forget_todo_records` → `forget_job` → `wake()` | – |
| (b) Restfenster zwischen erneuter Anspruchsprüfung und Commit (ohne await) | gering, PATCH gleich, nicht gefixt | – |
| (a) Modell-Auftrag im Eintrag eines druckenden Druckers statt mit „Print anyway“ auf freiem Drucker, wenn dessen Bündel schon voll ist | gering (Faltgrenze), nicht gefixt | – |
| (a)/(c) Trocknende oder gesperrte Drucker: Liste bietet „Print anyway“, Warteschlangen-Seite nicht | gering, Designfrage, nicht gefixt | – |
| (b) „Edit job“ auf inzwischen gestartetem Auftrag tut still nichts; „Power on again“ bleibt bis zur Verbindung | gering, nicht gefixt | – |

Nebenbei: `test_archive_plate_2603.py::test_run_migrations_adds_column_and_backfills_in_order`
schlägt auch auf `origin/farm` fehl („no such table: bug_reports“), nicht von diesem Branch.

## Runde 4

Nach `c113bc4cb`. Reviewer M–P.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Fester Auftrag mit knapper Spule **und** einem gar nicht geladenen Filament: Halt nannte nur die knappe Spule, Liste und Warteschlangen-Seite boten „Print anyway“ an, dessen Skip auch die Prüfung auf fehlendes Filament (#2799) überspringt; Druck mit unbelegtem Slot (schon vor diesem Branch auf farm) | echt, ernst, gefixt: Grund und Halt nennen beides; die Warteschlangen-Seite bietet „Print anyway“ nur, wenn jedes genannte Filament eine knappe Spule ist | `d51c8c422` |
| (a) Knappe Spule verschwindet aus der Liste, solange der Plattenwechsler leer ist (fest und „Any“) oder ein Sensor-Interlock einen festen Drucker hält (wie `365aa07ce` für die Platte) | echt, ernst (auf dieser Farm der häufige Weg), gefixt: Grund bleibt, Spule wird erfasst und gemeldet | `1756ecf3e` |
| (b) An einen Drucker gebundener Modell-Auftrag geht nach abgelehntem Upload oder leerem Wechsler zurück in den Pool und behält `skip_filament_check`: nächster Durchlauf überspringt jede Filamentprüfung auf einem anderen Drucker | echt, ernst (falscher Druck), gefixt: die Freigabe löscht den Skip | `754877be7` |
| (c) „Print anyway“ der Warteschlangen-Seite (ohne `printer_id`) umging das 409 für einen gerade druckenden Drucker | echt, schmales Fenster, ernst, gefixt: der eigene Drucker des Auftrags wird ebenso geprüft (nicht beim Start eines gestageten Auftrags) | `97852bd04` |
| (d) Mehrere Kopien eines Auftrags mit derselben knappen Spule: eine „Not enough …“-Meldung pro Kopie | echt, ernst (Flut), gefixt: einmal pro Drucker und Spule je Durchlauf | `c39eae5d4` |
| (d) „Any“-Auftrag mit gemeldetem Filament-Wartegrund: danach „Offline, no Auto On smart plug“ nie gemeldet (wie `1c070c20a` im festen Zweig) | echt, ernst, gefixt (nicht, wenn es wieder ein Filament-Wartegrund ist) | `c39eae5d4` |
| (d) Knappe Spule beim Plattenhalt gemeldet, danach im Leerlauf nochmals als Filament-Wartegrund (ohne Höchstwartezeit) | gering, gefixt | `c39eae5d4` |
| (a) `forget_job` während eines Durchlaufs: der Durchlauf schrieb die Reservierung für den vergessenen Auftrag zurück | gering, gefixt | `c888df072` |
| (c) Druckername „P1“ neben „P1 (left)“ in „Busy“: P1 galt als druckend | gering, gefixt (nur „(drying)“ und „(kept free …)“) | `d51c8c422` |
| (d) Nach Neustart ist ein „still“ gemerkter Grund vergessen; nächste Forderung kann ausbleiben | gering, nicht gefixt | – |
| (d) Tür auf/zu während eines Plattenhalts: Plattenmeldung je Zyklus | gering, nicht gefixt | – |
| (d) Neuer Auftrag vor einem gemeldeten Plattenhalt: Platte noch einmal gemeldet | gering, nicht gefixt | – |
| (d) „Filament Out of Stock“ bei Kopien vermutlich je Kopie (nur gelesen) | gering, nicht gefixt | – |
| (c) Trocknender Drucker: Liste bietet „Print anyway“, Warteschlangen-Seite nicht; Drucker ohne Slot-Hinweis verliert im „Any“-Eintrag seinen Knopf | gering, nicht gefixt | – |
| (b) „Edit job“ auf verschwundenem Auftrag still; Bind-Race auf PostgreSQL (theoretisch) | gering, nicht gefixt | – |

Nachträge zu Runde 4:
- `754877be7` war zu breit: ein vom Scheduler zugeordneter Modell-Auftrag
  behält sein „Print anyway“ nach abgelehntem Upload absichtlich (#3210,
  Upstream-Test `test_what_the_job_carries_for_any_printer_stays`). Korrigiert
  in `6a96041cd`: nur ein beim Start an den Drucker gebundener Auftrag verliert es.
- Entscheidung des Nutzers zur Abwägung aus Runde 3: dieselbe Forderung eines
  Modell-Auftrags wird nach **10 Minuten** erneut gemeldet (`c8afc15ae`).

## Runde 5

Nach `899211615`. Reviewer Q–T.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (b) `_model_assigned` aus `6a96041cd` unzuverlässig: während des Uploads aus dem Speicher entfernt, alte Einträge aus einer früheren Zuordnung bleiben stehen; ein vom Nutzer gebundener Auftrag konnte seinen Skip nach abgelehntem Upload behalten (Druck ohne Filamentprüfung auf einem anderen Drucker) | echt, ernst, gefixt: die Start-Route merkt sich den gebundenen Drucker (`note_bound_at_start`), die Freigabe löscht den Skip nur für genau diesen | `e0bef1886` |
| (a) Knappe Spule hinter Platte, leerem Wechsler oder belegtem Drucker plus ein gar nicht geladenes Filament: nur die Spule genannt, „Print anyway“ angeboten (Gegenstück zu `d51c8c422` auf den Gate-Wegen und im Modellzweig) | echt, ernst, gefixt | `e0bef1886` |
| (d) „Filament Out of Stock“ fehlte, wenn zugleich eine Spule knapp ist | echt, mittel, gefixt | `e0bef1886` |
| (c) Cross-Model-Grund: folgt ein Modell mit „No active … printers“ oder „File was sliced for …“, blieb dessen Text am vorigen Modell, „Busy“ ging verloren, „Print anyway“ erschien für einen druckenden Drucker | echt, ernst, gefixt | `0aefe0d61` |
| (d) Ohne Höchstwartezeit meldete jede Kopie eines Auftrags denselben Filament-Wartegrund (fest und „Any“) | echt, ernst (Flut), gefixt: einmal pro Drucker, Modell und Wortlaut je Durchlauf | `a9f3487c4` |
| (d) Datei im Papierkorb mit mehreren Aufträgen: eine Meldung pro Auftrag | echt, ernst (Flut), gefixt: einmal pro Datei | `a9f3487c4` |
| (d) Modell-Auftrag nach Bearbeitung mit neuer knapper Spule: nicht gemeldet, weil der gespeicherte Grund schon „needs more filament“ sagte | echt, mittel, gefixt: der gespeicherte Grund zählt nur ohne gemerkte Spulen | `a9f3487c4` |
| (d) Neuer Auftrag vor einem gemeldeten festen Auftrag meldete dasselbe noch einmal (aus Runde 4 offen) | gering, gefixt | `a9f3487c4` |
| (b) Slot einrichten weckt den Scheduler nicht sofort | gering, nicht gefixt (nächster regulärer Durchlauf) | – |

Tests nach der Runde: Backend-Auswahl 3010 bestanden, Frontend (To do, Druckdialog, Warteschlange, utils, hooks) 128 Dateien, 2112 Tests bestanden; `tsc` ohne Fehler.

## Runde 6

Nach `b1e473bdd`. Reviewer U–X.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (d) Fester Drucker kommt von „Offline“ direkt zu „Waiting for plate confirmation“: nie gemeldet (jede Forderung nach einer Forderung galt als nichts Neues; älter als dieser Branch) | echt, ernst, gefixt: Wechsel weg von „Offline“ zu einer anderen Forderung wird gemeldet | `0e13c785d` |
| (a) „Filament Out of Stock“ ging verloren, wenn ein fester Auftrag zuerst bei druckendem Drucker gesehen wurde (Regression aus `e0bef1886`) | echt, ernst, gefixt | `0e13c785d` |
| (a)/(d) Knappe Spule plus gar nicht geladenes Filament: die Meldung nannte nur die Spule, das fehlende Filament stand in keiner Meldung | echt, ernst, gefixt: die Spulen-Meldung nennt „not loaded: …“ | `0e13c785d` |
| (c) Drucker- oder Farbname mit „: “ zerschnitt die Filamentliste (Regression aus `0aefe0d61`), Warteschlangen-Seite bot „Print anyway“ | echt, gering, gefixt: Modellgrenze nur vor bekannten Modellgründen | `1af2416e4` |
| (b) „Print anyway“ auf dem Drucker, auf dem ein Modell-Auftrag schon sitzt: Bindung nicht gemerkt, Skip ging mit in den Pool | echt, gering, gefixt | `0e13c785d` |
| (d) Nur ein gemerkter Grund pro Drucker; Papierkorb-Schlüssel nach zuletzt gewählter Variante | gering, gefixt | `0e13c785d` |
| (b) Nach Neustart behält ein vom Nutzer gebundener Auftrag den Skip bei Freigabe | gering, wie `farm`/Upstream, dokumentiert, nicht gefixt | – |
| (a) „Print anyway“ der Warteschlangen-Seite (ohne Drucker) auf zugeordnetem Modell-Auftrag reist mit in den Pool | so gewollt (#3210, Upstream-Test), nicht geändert | – |
| (d) Zwei Modell-Aufträge mit gleichem Wortlaut erreichen im selben Durchlauf Priorität: nur eine Prioritätsmeldung | gering, nicht gefixt (Spulen je einzeln gemeldet) | – |

Tests nach der Runde: Backend-Auswahl 3016 bestanden, Frontend 129 Dateien, 2116 Tests bestanden.

## Runde 7

Nach `f2c2494cd`. Reviewer Y, Z, AA, AB.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Fester Auftrag ohne gespeicherte Slot-Zuordnung auf belegtem oder gesperrtem Drucker: die knappe, geladene Spule erschien zusätzlich als „nicht geladen“; „Print anyway“ verschwand, falsches „Out of Stock“ möglich (Regression aus `e0bef1886`) | echt, ernst, gefixt: die Zuordnung, die der Auftrag dort bekäme, wird berechnet (wie für die knappen Spulen) | `5e5bbf425` |
| (b) „Print anyway“ für festen Auftrag ohne gespeicherte Zuordnung während der Plattenwartezeit: 200 „Released“ ohne Rückfrage, nichts übersprungen, nach „Plate is clear“ wieder gehalten | echt, ernst (kaputte Aktion), gefixt: die Start-Route fragt wie der Scheduler | `9f3783e2d` |
| (d) Plattenwartezeit mit kurzem Verbindungsabbruch: Plattenmeldung bei jeder Wiederverbindung (Regression aus `0e13c785d`) | echt, ernst (Flut), gefixt: Rückkehr zur Forderung vor „Offline“ ist nicht neu | `5e5bbf425` |
| (d) „Filament Out of Stock“ je Kopie eines Auftrags | echt, ernst (Flut), gefixt: einmal pro Drucker, Modell und Mangel je Durchlauf | `5e5bbf425` |
| (d) Zweite Kopie auf derselben knappen Spule mit zusätzlich fehlendem Filament: fehlendes Filament nie gemeldet | echt, ernst, gefixt | `5e5bbf425` |
| (c) Cross-Model-Grund mit abgelehntem Upload („P3 refused …“) wurde nicht getrennt, „Print anyway“ für druckenden Drucker auf der Warteschlangen-Seite | echt, ernst (selten), gefixt | `833632569` |
| (b) Bearbeiten-Dialog machte aus einem gebundenen „Any“-Auftrag einen festen (Folge von `ae738b20d`) | echt, gering, gefixt: auf demselben Drucker gespeichert, bleibt die Bindung | `46d058dd7` |
| (a) `_bound_at_start` wird nie geleert | gering (Speicher, sichere Richtung), nicht gefixt | – |
| (c) Modell-Eintrag ohne AMS-Bilder: „Print anyway“ für „weitere“ Drucker fehlt | gering (fehlender Knopf, Bilder sind normal da), nicht gefixt | – |
| (d) Nach Neustart in der Plattenwartezeit einmal „Out of Stock“ erneut | gering, wie die entschiedenen Neustart-Fälle | – |

Tests nach der Runde: Backend-Auswahl 3022 bestanden, 1 fehlgeschlagen: `test_queue_todo_wake.py::test_wake_runs_a_pass_well_before_the_interval` (Zeitgrenze 1 s, 1,75 s gemessen, während parallel Vitest lief). Datei unverändert gegenüber `farm`, der Durchlauf ist im Test ein Mock; unter Last je 12 Wiederholungen auf `farm` und Branch alle grün. Frontend 130 Dateien, 2119 Tests bestanden.

Der Nutzer hat erlaubt, über Runde 8 hinaus weitere Runden anzuhängen, bis eine Runde nichts Ernstes mehr findet.

## Runde 8

Nach `7a94ea133`. Reviewer AC–AF.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a)/(b) Start eines festen Auftrags las den Merkspeicher des letzten Durchlaufs (Regression aus `9f3783e2d`): eine eben getauschte Spule galt als knapp, „Print anyway“ schaltete die Filamentprüfung dauerhaft ab | echt, ernst, gefixt: die Start-Prüfung rechnet frisch | `9db946e8a` |
| (d) Neue Platte nach einem still durchgewarteten Druck und einem Verbindungsabbruch nie gemeldet (Regression aus `5e5bbf425`) | echt, ernst, gefixt | `5fcdeff9d` |
| (d) Platte, die entstand, während die Datei im Papierkorb lag: nach dem Wiederherstellen nie gemeldet (älter) | echt, ernst, gefixt | `5fcdeff9d` |
| (d) Während „Offline“ hinzugefügte Kopie meldet die Platte bei Rückkehr noch einmal | gering, gefixt | `5fcdeff9d` |
| (d) „Out of Stock“ einmal pro Drucker und Filament auch für verschiedene Aufträge | gering (dieselbe Sache zu kaufen), nicht gefixt | – |
| (c) „Print anyway“ auf Drucker mit leerem Plattenwechsler | gering, wie trocknender/gesperrter Drucker, nicht gefixt | – |
| (c) Fehlgeschlagene Spulenzuweisung lädt die Liste nicht neu | gering, nicht gefixt | – |
| (a) Mapping-Protokoll auf INFO | gering, gefixt (quiet) | `9db946e8a` |

Statt der Flickregel für „Offline“ (Runden 6 und 7) merkt sich jeder feste Auftrag jetzt, was ihm seit dem letzten Druck seines Druckers gemeldet wurde; nur Neues wird gemeldet.

Wunsch des Nutzers während der Runde: Überschrift einer „Any“-Gruppe nennt den Drucker, wenn alle Einträge nur nach ihm fragen (`3ee3be4e1`).

Tests nach der Runde: Backend-Auswahl 3027 bestanden, To-do-Frontend 20 Dateien, 309 Tests bestanden.

## Runde 9

Nach `6b46212f9` und den Überschrift-Commits. Reviewer AG–AJ.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a)/(d) Gemerkte Meldungen eines Auftrags, der während eines Drucks nie „Busy“ zeigt (Datei im Papierkorb), blieben stehen und unterdrückten die nächste Platte, auch die eines anderen Auftrags (Regression aus `5fcdeff9d`) | echt, ernst, gefixt: druckt der Drucker, sind die Meldungen seiner Aufträge erledigt; Bearbeiten oder Verschieben fragt neu | `ec85e7cde` |
| (d) Nach Neustart in der Plattenwartezeit und kurzem Verbindungsabbruch die Platte noch einmal gemeldet | gering, gefixt: unveränderte Forderung zählt als gemeldet | `ec85e7cde` |
| (a)/(b) Start-Prüfung eines festen Auftrags nahm die gespeicherte Zuordnung, wie sie ist; der Druck selbst verwirft eine unpassende und füllt Lücken | echt, ernst, gefixt: dieselbe Zuordnung wie beim Versand | `ec85e7cde` |
| (b) „Print anyway“ für eine knappe Spule übersprang die Frage nach fehlendem Filament | echt, ernst, gefixt: fehlendes Filament wird zuerst gefragt | `ec85e7cde` |
| (b) Prüfung auch für vorgemerkte Aufträge (manual_start) | gering, gefixt: nur nicht vorgemerkte | `ec85e7cde` |
| (c) Überschrift „Any <Modell>“ nannte den Drucker, obwohl er eine eigene Gruppe hat oder ein Auftrag einen anderen Drucker anbietet | echt, gefixt; Name ist ein Link zur Druckerkarte | `b31c7d6a9` |
| (c) Überschrift wechselt zwischen Modell und Drucker, wenn ein zweiter Drucker hinzukommt | gering, gewollt | – |
| (b) Zeitfenster zwischen Prüfung und Schreiben beim Start | gering, wie bisher (Prüfung des Versandanspruchs direkt vor dem Schreiben) | – |

Tests nach der Runde: Backend-Auswahl 3061 bestanden, 1 Fehler aus dem Zwischenstand (Startroute ohne Rücksetzen des Druckers) danach gefixt; alle Start-Tests 912 bestanden. To-do-Frontend 21 Dateien, 310 Tests bestanden.

## Runde 10

Nach `6df6d02d7`. Reviewer AK–AN.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (b)/(c) „Print anyway“ auf die Frage nach fehlendem Filament übersprang die knappe Spule (Spiegelbild des Fundes aus Runde 9) | echt, ernst, gefixt: die Frage nennt auch die knappen Spulen | `d675c8ead`, `e3a7bf628` |
| (a)/(b) Erste Start-Prüfung eines festen Auftrags las eine gespeicherte Zuordnung, die der Druck verwerfen würde; „Print anyway“ behielt sie dann und druckte vom falschen Slot | echt, ernst, gefixt: abweichende Zuordnung wird eigens geprüft, sonst wie bisher (Upstream-Tests unverändert) | `d675c8ead`, `e3a7bf628` |
| (a) Eintrag und Meldung für belegten Drucker lasen eine nicht mehr passende gespeicherte Zuordnung bzw. ließen eine Lücke aus | echt, ernst, gefixt: Zuordnung wie beim Versand | `196458699` |
| (d) „Any“-Auftrag: zweiter Papierkorb nie gemeldet (älter) | echt, ernst, gefixt: gemeldetes endet, sobald der Auftrag etwas anderes zeigt | `196458699` |
| (d) Bearbeiten während „Offline“ meldete danach dieselbe Platte erneut (aus `ec85e7cde`) | gering, gefixt: Bearbeiten lässt Gemeldetes stehen | `196458699` |
| (b) Vorgemerkter Auftrag ohne gespeicherte Zuordnung: Hinweis „freigegeben“, obwohl der nächste Durchlauf ihn wieder anhält | gering, nicht gefixt | – |
| (d) Druck außerhalb von Bambuddy hebt die Plattensperre nicht auf | gering, älter, nicht gefixt | – |

Tests nach der Runde: Backend-Auswahl 3901 bestanden (mit `test_print_queue_api.py`), Frontend (Hooks, To do, Queue, Utils) 116 Dateien, 1794 Tests bestanden.

## Runde 11

Nach `7a734fd51`. Reviewer AO–AR.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a)/(b) „Print anyway“ druckte mit der alten gespeicherten Zuordnung, nicht mit der, nach der gefragt wurde (der Versand prüft sie mit Skip nicht mehr); ein Slot konnte aus einem Fach mit anderem Filament drucken (AO und AP unabhängig) | echt, ernst, gefixt: „Print anyway“ speichert die gefragte Zuordnung | `6e3919264` |
| (d) Fester Auftrag: zweiter Papierkorb in derselben Plattenwartezeit nicht gemeldet | echt, ernst, gefixt | `f439b7baa` |
| (c) Fehler beim Lesen der gespeicherten Zuordnung verdeckte die Frage nach fehlendem Filament (500) | gering, gefixt | `6e3919264` |
| (b) Vorgemerkter Auftrag wird schon während des Drucks gefragt | gering, nicht gefixt | – |
| (b) Modell-Auftrag mit gespeicherter Zuordnung beim Binden; gebundener Drucker ohne einen Typ: knappe Spule nicht genannt (Wettlauf) | gering, nicht gefixt | – |
| (c) Kombinierter Dialog: zweimal „Print anyway“ im Text | gering, nur Text | – |
| (d) Plattenmeldung nach Löschen/Verschieben des meldenden Auftrags; Kopien einer Papierkorb-Datei | gering, älter | – |

Tests nach der Runde: Backend-Auswahl 3904 bestanden.

## Runde 12

Nach `6e2490489`. Reviewer AS–AV.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (b) „Print anyway“ speicherte eine Zuordnung ohne jedes Fach ([-1]); der Versand verwarf sie und ließ den Auftrag scheitern (Regression aus `6e3919264`) | echt, ernst, gefixt: Slots ohne neues Fach behalten das gespeicherte; nur bei verbundenem Drucker; vor der Prüfung des Versandanspruchs berechnet | `897ab598d` |
| (d) Kopien eines „Any“-Auftrags meldeten eine Wartesituation ohne Filamentbezug (alle Drucker offline) je Kopie (älter, wie Upstream) | echt, ernst (Flut), gefixt: einmal pro Durchlauf | `e03658f66` |
| (a) Vorgemerkter Auftrag zeigte „Filament laden“ weiter, obwohl geladen (gespeicherte Teilzuordnung statt der Zuordnung beim Start) | echt, ernst, gefixt | `5933a00ad` |
| (d) Zweites ausgehendes Filament oder Farbwechsel auf ebenfalls fehlende Farbe: kein zweites „Out of Stock“ | gewollt („einmal pro Auftrag“, #3590, durch bestehenden Test abgesichert), nicht geändert | – |
| (d) Später angelegte Kopie meldet Filamentwarten bzw. knappe Spule einmal erneut | gering (einmal pro Nutzeraktion), nicht gefixt | – |
| (c) Launcher schließt vor der Antwort auf „Print anyway“: keine Rückmeldung; Slot-Hinweis nennt den Drucker unter der Drucker-Überschrift noch einmal | gering, nicht gefixt | – |

Tests nach der Runde: siehe Runde 13.

## Runde 13

Nach `ba5f6e788`. Reviewer AW–AZ. Backend-Auswahl nach Runde 12: 3932 bestanden.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (b) „Print anyway“ bei ausgeschaltetem Drucker behielt die nicht mehr passende gespeicherte Zuordnung, obwohl nach der neuen gefragt wurde (Regression aus `897ab598d`) | echt, ernst, gefixt: auch ohne Verbindung gespeichert, wie die Frage | `2c29031e0` |
| (a) Zusammengeführte Zuordnung konnte zwei Slots ein Fach geben | gering, gefixt | `2c29031e0` |
| (a)/(b) Gefüllte Zuordnung länger als die gespeicherte wurde nicht gespeichert | gering, gefixt | `2c29031e0` |
| (b) Gebundener „Any“-Auftrag mit gespeicherter Zuordnung: Frage auf frischer Zuordnung | gering, selten, nicht gefixt | – |
| (d) Verschiedene Aufträge desselben Modells mit gleichem Grund: eine Meldung | gewollt (wie bei festen Aufträgen) | – |
| (c) Frontend | nichts Ernstes | – |

Tests nach der Runde: Backend-Auswahl 3939 bestanden.

## Runde 14

Nach `dbc06c7ef`. Reviewer BA–BD.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (b) Gespeicherte Zuordnung länger als die neue (vom Slicer über den virtuellen Drucker): „Print anyway“ behielt die alte, nicht mehr passende | echt, ernst, gefixt | `6380815ec` |
| (a) Start mit Drucker band einen „Any“-Auftrag samt Zuordnung eines anderen Druckers (z. B. nach abgelehntem Upload); gleicher Typ, falsche Farbe möglich | echt, ernst, gefixt: beim Binden neu zugeordnet wie im Scheduler (#3239) | `23c188fbd` |
| (d) „Any“-Auftrag: neue Forderung nach einer anderen Forderung (Papierkorb → offline, offline → Filament fehlt) nie gemeldet (teils wie Upstream) | echt, ernst, gefixt: gemeldet, schon Gemeldetes nicht erneut | `8e27b2374` |
| (c) Frontend | nichts Ernstes; Probetest „Edit job“ behält Zwangsfarbe eines gebundenen Auftrags übernommen | `94588452a` |
| (d) Nach Bearbeiten neue fehlende Farbe ohne neue Start-Meldung | gering, nicht gefixt | – |

Tests nach der Runde: Backend-Auswahl 3946 bestanden.

## Runde 15

Nach `c108c2b20`. Reviewer BE–BH.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a)/(d) „Any“-Auftrag: Seit `8e27b2374` meldete jede Änderung der Druckernamen im Grund erneut „Job wartet“ (Drucker kommen einer nach dem anderen beschäftigt zurück, Filamentwarten neu formuliert, Grund mit zwei Modellen bei jedem Durchlauf) | echt, ernst (Meldungsflut), gefixt: neu nur, wenn eine neue Art von Forderung dazukommt (ohne Druckernamen); Filamentwarten → Filamentwarten bleibt still wie vorher | `42d7b6701` |
| (a)/(b) Start mit Drucker behielt bei einem Drucker mit Düsenwechsler (H2C) die gespeicherte Düsenzuordnung; der Scheduler verwirft sie | gering, eindeutig, gefixt wie im Scheduler | `e6d525de2` |
| (b) Endpunkte: abgelehnter Start verändert nichts, Frage auf frischer Zuordnung, Zusammenführung in allen Längen richtig | nichts Ernstes | – |
| (c) Frontend: Startdialog, Überschrift mit einem Drucker, Print anyway, i18n | nichts Ernstes | – |
| (c) Launcher ausgeblendet, wenn nur Prepare-Zeilen da sind (nicht im Zähler, #3640) | gewollt | – |

Tests nach der Runde: Backend-Auswahl 4071 bestanden, Start-/Anyway-/Meldungstests danach 1156 bestanden.

## Runde 16

Nach `f2dd2c0b6`. Reviewer BI–BL.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a)/(d) „Any“-Auftrag: Nach einer stillen Umformulierung (Drucker verlässt die Offline-Liste) wurden die gemeldeten Forderungen im nächsten Durchlauf verworfen; eine danach wirklich neue Forderung (Plattenwechsler leer, Filament laden) wurde nie gemeldet (Regression aus `42d7b6701`) | echt, ernst (verlorene Meldung), gefixt: die Umformulierung zählt als gemeldet | `f2ac2a883` |
| (a)/(d) Abgelehnter Upload eines weiteren Druckers zählte als neue Forderung | gering, gefixt (hat eigene Meldung) | `f2ac2a883` |
| (d) Grund mit zwei Modellen: welches Modell was verlangt, geht in den Arten verloren | gering, nicht gefixt | – |
| (d) Druckernamen mit „; “ oder „: “ werden zu Arten | gering, selten, nicht gefixt | – |
| (b) Start mit Drucker auf H2C: Ablehnungen ändern nichts, andere Drucker behalten ihre Düsenzuordnung | nichts Ernstes; Tests übernommen | `9d14ca306` |
| (c) Frontend: Überschrift mit einem Drucker, Dialoge bei neuen Daten, Fehlerwege | nichts Ernstes; Tests übernommen | `479849f2d` |
| (c) Knöpfe Plate is clear/Refill/Start/Print anyway am Handy 36 statt 44 px; abgeschnittene Namen; Überschrift sieht nicht wie ein Link aus | gering, schon auf `farm`, nicht gefixt | – |

Tests nach der Runde: Backend-Auswahl 4085 bestanden.

## Runde 17

Nach `74d7c9aac`. Reviewer BM–BP. Der Meldungs-Reviewer hat ganze Farmtage über viele Durchläufe simuliert.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (b) Zweites „Print anyway“ auf denselben Drucker wurde angenommen, bis der nächste Durchlauf ihn beanspruchte; der zweite Auftrag druckte danach ohne Filamentprüfung | echt, ernst, gefixt: abgelehnt, solange ein anderer wartender Auftrag mit übersprungener Prüfung dorthin geht | `4deced761` |
| (a) „Any“-Auftrag: Solange ein Drucker des Modells aus war, endeten die gemeldeten Forderungen nie; dieselbe Forderung Stunden später (Plattenwechsler wieder leer, Filament wieder fehlend) wurde nie mehr gemeldet | echt, ernst (verlorene Meldung), gefixt: Forderungen enden, wenn der Grund sie nicht mehr stellt | `a38438e81` |
| (d) Flut: Filamentwarten wich einem anderen Grund und meldete Bekanntes erneut (morgens, und tagsüber bei abwechselnden Druckern innert Sekunden) | echt, ernst, gefixt: die 10-Minuten-Sperre gilt je Art der Forderung, nicht nur für den genauen Text | `a38438e81` |
| (d) Datei eines „Any“-Auftrags ein zweites Mal im Papierkorb, Drucker aus: nicht gemeldet | echt, ernst, gefixt (mit demselben Commit) | `a38438e81` |
| (a) Grund mit zwei Modellen und abgelehntem Upload galt als „fragt nichts“ (schon auf `farm`) | ernst, selten, gefixt | `a38438e81` |
| (d) Plattenwechsler leert sich zum zweiten Mal: keine „Job wartet“ | gering, mit demselben Commit gefixt | `a38438e81` |
| (c) Frontend | nichts Ernstes; Test der Wartegründe übernommen | `a38438e81` |

Tests nach der Runde: Backend-Auswahl 4221 bestanden.

## Runde 18

Nach `c9384a2e1`. Reviewer BQ–BT. Der Meldungs-Reviewer hat einen Farm-Simulator mit falscher Uhr gebaut (3 X1C, 2 P1S, ganze Tage, Neustart); er ist als Test übernommen.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (b) „Print anyway“ wurde dauerhaft abgelehnt, sobald ein anderer Auftrag mit übersprungener Prüfung auf dem Drucker lag, auch einer für morgen; die To-do-Liste bot den Knopf weiter an (Regression aus `4deced761`) | echt, ernst, gefixt: der Drucker gilt nur bis zum nächsten Durchlauf als vergeben, für den Auftrag, der eben dorthin geschickt wurde; Liste und Start sehen dasselbe | `73648a63a` |
| (a) Forderung, die während eines Filamentwartens dazukommt (Drucker geht offline), wurde nie gemeldet (Regression aus `a38438e81`) | echt, ernst, gefixt | `73648a63a` |
| (a) Gleiche Forderung, still durch die 10-Minuten-Sperre nach einer Phase „alle beschäftigt“, galt nicht als gemeldet; eine neue Forderung danach ging verloren (schon vorher so) | echt, ernst, gefixt | `73648a63a` |
| (d) Flut: Untätiger Drucker ohne Farbe mit wackligem WLAN meldete bei jedem Durchlauf (Modus aus) | echt, ernst, gefixt: jede gemeldete Art behält ihre eigene Zeit | `2a8ab4a4d` |
| (d) Modus „Loaded filament first“ an: Forderungen neben dem Filamentwarten (Drucker aus, Plattenwechsler leer) wurden nie gemeldet (schon auf `farm`) | echt, ernst, gefixt: was neben dem Filament verlangt wird, wird wie im anderen Modus gemeldet | `2a8ab4a4d` |
| (b) Zweites „Print anyway“: erst Frage, dann Ablehnung; Text sagt nicht, warum | gering, nicht gefixt | – |
| (b) Ungebundener „Any“-Auftrag mit übersprungener Prüfung wird nicht erkannt | gering, nicht gefixt | – |
| (d) Modus aus, zwei Drucker abwechselnd: dieselben Forderungen alle 10 Minuten | entspricht der Entscheidung „nach 10 Minuten erneut“ | – |
| (c) Frontend | nichts Ernstes; Test übernommen | `73648a63a` |

Tests nach der Runde: Backend-Auswahl 4273 bestanden.

## Runde 19

Nach `0d5fd0eeb`. Reviewer BU–BX.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a)/(d) Modus „Loaded filament first“ an: Auftrag mit Dateien für zwei Modelle meldete sein Filamentwarten sofort (trotz Frist) und nach jeder Rückkehr erneut; ein knapper Spulen-Zusatz zählte als neue Forderung (Regression aus `2a8ab4a4d`) | echt, ernst, gefixt: jeder Modellteil wird für sich gelesen | `35d544bde` |
| (d) Modus an mit Frist: Kopien eines Auftrags wurden je einzeln gemeldet, weil sich nur ihr Countdown unterscheidet | echt, ernst, gefixt: Countdown beim Vergleich weggelassen | `35d544bde` |
| (a)/(b) Für „Print anyway“ vermerkter Drucker blieb nach Löschen des Auftrags vergeben, solange die Warteschlange leer war | gering, gefixt | `f24d9f0f3` |
| (b) Auftrag, der beim Anlegen oder Bearbeiten die Prüfung übersprungen bekommt, sperrt den Drucker erst ab dem nächsten Durchlauf | gering, Abwägung (ein Durchlauf); nicht gefixt | – |
| (b) Liste und Start können sich einen Durchlauf lang uneinig sein (Drucker für einen anderen Auftrag freigehalten) | gering, nicht gefixt | – |
| (c) Frontend: tsc, eslint, i18n, 845 Tests grün | nichts gefunden | – |

Tests nach der Runde: Backend-Auswahl 4295 bestanden.

## Runde 20

Nach `ed201897a`. Reviewer BY–CB. Der Meldungs-Reviewer hat den Farm-Simulator auf mehrere Aufträge und Kopien erweitert (36 Kombinationen aus Modus, Modellen, Kopien und Durchläufen, mit Neustart, Bearbeiten, Papierkorb, Vorrang und abgelehntem Upload); er ist als Test übernommen.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Auftrag, der Vorrang bekommt, wurde im selben Durchlauf zweimal gemeldet | echt, gefixt | `53366040f` |
| (b) Nach dem Bearbeiten eines „Print anyway“-Auftrags war sein Drucker nicht mehr vermerkt | echt, gefixt | `53366040f` |
| (b) „Any“-Auftrag, der neben einem Auftrag mit Vorrang eingeordnet ist, bekam keinen „Print anyway“-Knopf, obwohl ein freier Drucker nur eine knappe Spule hatte; der Start hätte ihn angenommen | echt, ernst, gefixt: die Liste bietet „Print anyway“ ohne festen Drucker an | `96c1a2ff7` |
| (d) Flut: Nach einem abgelehnten Upload meldete der Auftrag 30 bis 90 Sekunden später noch einmal, was er eben gemeldet hatte | echt, ernst, gefixt: auch hier zählt nur eine neue Art von Forderung | `8cfb0c4c9` |
| (d) Nach einem Neustart ging eine neue Forderung verloren, dafür kam später die alte noch einmal | echt, ernst, gefixt: der gespeicherte Grund gilt nach dem Neustart als gemeldet | `8cfb0c4c9` |
| (d) Kopien, die im selben Durchlauf Vorrang bekommen, meldeten je einzeln (ihre Liste beschäftigter Drucker unterscheidet sich) | echt, ernst, gefixt: beschäftigte Drucker zählen beim Vergleich nicht, Vorrang einmal je Drucker und Modell | `8cfb0c4c9` |
| (d) Eine Kopie wiederholt einen Durchlauf später, was eine andere Kopie gemeldet hat | entspricht der Entscheidung „Kopien einmal je Durchlauf“ | – |
| (c) Frontend: 386 Tests grün | nichts gefunden | – |

Tests nach der Runde: Backend-Auswahl 4370 bestanden.

## Runde 21

Nach `f02c331a6`. Reviewer CC–CF. Zwei Funde waren Rückschritte aus den Fixes von Runde 20.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a)/(b) Das „Print anyway“ ohne Drucker aus `96c1a2ff7` schickte einen Auftrag, der vor dem Auftrag mit Vorrang steht, auf den für diesen frei gehaltenen Drucker; der Start hätte ihn dort abgelehnt | echt, ernst, gefixt: der Knopf ist an den freien Drucker mit knapper Spule gebunden und nennt ihn (neues Feld `short_only_elsewhere`, additiv) | `115174aec` |
| (a)/(d) Zwei verschiedene Aufträge eines Modells, die im selben Durchlauf Vorrang bekommen: nur einer wurde gemeldet, der andere nie (Rückschritt aus `8cfb0c4c9`); ebenso nach einer Nebenforderung eines anderen Auftrags | echt, ernst, gefixt: Vorrang wird einmal je Datei gemeldet, nicht je Modell | `e59994b20` |
| (c) Zwei Knöpfe „Print anyway“ ohne Auftragsnamen in einem Eintrag; Überschrift nannte den frei gehaltenen Drucker | echt, gefixt: Knöpfe nennen den Auftrag, Überschrift bleibt „Any <Modell>“ | `98600c27e` |
| (d) `_told_restored` wird nie geleert | gering (wenige Zahlen im Speicher), nicht gefixt | – |
| (d) Neustart an jeder Stelle eines simulierten Tages (192 Fälle), Wiederholung nach abgelehntem Upload nach 10 Minuten | nichts gefunden | – |

Tests nach der Runde: Backend-Auswahl 4411 bestanden, Frontend To-do 322 bestanden, tsc und eslint sauber.

## Runde 22

Nach `7d8f6b49e`. Reviewer CG–CJ. Kein Rückschritt aus Runde 21 gefunden.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Auftrag mit Drucker-Alternativen (#671) vor einem Auftrag mit Vorrang: „Print anyway“ ohne Drucker nahm den für den anderen frei gehaltenen Drucker (schon vorher so) | echt, ernst, gefixt: kein „Print anyway“, solange einer seiner Drucker für einen anderen Auftrag frei gehalten wird | `084be1782` |
| (a) Eingeordneter Auftrag, dem auf einem dritten Drucker ein Filament ganz fehlt, bekommt kein „Print anyway“ auf dem freien Drucker | gering, gehört zum bekannten Fall „andere Drucker ohne Knopf“; nicht gefixt | – |
| (b) Endpunkte, `short_only_elsewhere` und Druckerrechte | nichts gefunden; Test übernommen | `084be1782` |
| (c) Frontend: Knöpfe für andere Drucker, Schlüssel, Überschrift | nichts gefunden; Test übernommen | `084be1782` |
| (d) Vorrang-Meldungen von Kopien (Bibliothek, Archiv, zwei Modelle) und verschiedenen Aufträgen; Neustart | nichts gefunden; Tests übernommen | `e0745f443` |

Tests nach der Runde: Backend-Auswahl 4427 bestanden.

## Runde 23

Nach `d876b5648`. Reviewer CK–CN. Endpunkte und Frontend diesmal vor allem ausserhalb von „Print anyway“ geprüft (alle Aktionen mit Rechten und Druckerbereich, Launcher, Dialoge, i18n).

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Benutzer, der den frei gehaltenen Drucker nicht sieht, bekam für einen Auftrag mit Drucker-Alternativen trotzdem „Print anyway“ ohne Drucker; der Auftrag nahm den frei gehaltenen Drucker | echt, ernst (selten), gefixt: die Route prüft auch Drucker ausserhalb der Sicht, ohne sie zu nennen | `3f2e178a8` |
| (a) Derselbe Knopf fehlte, wenn der Auftrag mit Vorrang vor ihm steht (dann ungefährlich) | gering, gefixt: die Reihenfolge zählt | `3f2e178a8` |
| (d) „Filament Out of Stock“ eines „Any“-Auftrags wurde nach jedem Druck erneut gemeldet, solange anderswo ein Plattenwechsler leer war | echt, ernst, gefixt: vergessen erst, wenn der Auftrag gesendet wird | `67092446e` |
| (d) „Filament Out of Stock“ eines festen Auftrags wurde bei jedem Ausschalten durch den Smart Plug erneut gemeldet („PLA Lava Red“ gegen „PLA (Lava Red)“) | echt, ernst, gefixt: beide Schreibweisen gelten als dieselbe | `67092446e` |
| (d) Fester und „Any“-Auftrag melden denselben leeren Plattenwechsler im selben Durchlauf je einmal | gering, nicht gefixt | – |
| (c) Fokus geht verloren, wenn sich das Panel nach dem letzten Eintrag selbst schliesst; kein Fokus-Fang im Panel; abgelehnte Plattenbestätigung zeigt den englischen Servertext (wie auf der Druckerkarte) | gering, nicht gefixt | – |
| (b) Alle Aktionen mit Teilrechten und Druckerbereich | nichts gefunden; Test übernommen | `b738d0cea` |

Tests nach der Runde: Backend-Auswahl 4503 bestanden, Frontend To-do 329 bestanden, tsc und eslint sauber.

## Runde 24

Nach `e563560b9`. Reviewer CO–CR. Der Frontend-Prüfer hat die Liste aus echten `build_todo`-Daten für 19 Farm-Zustände gezeichnet und jeden Knopf angeklickt; der Test ist übernommen.

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (d) „Filament Out of Stock“ eines „Any“-Auftrags kam nach Wiederauffüllen und erneutem Ausgehen nicht noch einmal (Rückschritt aus `67092446e`) | echt, ernst, gefixt: ein Filamentwarten ohne „none left“ beendet die Knappheit | `77b46d8d5` |
| (b) „Print anyway“ ohne Drucker für einen Auftrag mit Drucker-Alternativen, obwohl ein später eingereihter Auftrag eben mit „Print anyway“ auf einen seiner Drucker geschickt wurde; er nahm diesen Drucker | echt, ernst, gefixt: solche Drucker zählen wie frei gehaltene | `9155320e5` |
| (a) Ungefährliches „Print anyway“ fehlte, wenn der Benutzer den Auftrag mit Vorrang nicht sieht (nur eigene Aufträge, Druckerbereich) | gering, gefixt: die Route liest die Reihenfolge aller frei haltenden Aufträge | `1ada62357` |
| (c) Knopf fehlte für einen knappen Drucker ohne AMS-Bild in diesem Durchlauf | gering, gefixt: der Drucker wird namentlich genannt | `1ada62357` |
| (c) „Print anyway“ für den knappen Drucker liegt hinter dem Bildwechsel, wenn der Eintrag den anderen Drucker zeigt | gering, nicht gefixt | – |
| (d) Erste Farbe kommt im selben Durchlauf zurück, in dem eine zweite ausgeht: die zweite wird nicht gemeldet | gering (Zeitpunkt), nicht gefixt | – |

Tests nach der Runde: Backend-Auswahl 4516 bestanden, Frontend To-do 405 bestanden, tsc und eslint sauber.

## Runde 25

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Mit „Shortest job first“ las die To-do-Liste die Warteschlange nach Position, der Scheduler nach Druckzeit: „Print anyway“ eines kurzen Auftrags konnte den Drucker eines längeren nehmen | schwer, gefixt: gleiche Reihenfolge wie der Durchlauf | `d8868e2ee` |
| (b) Out of Stock eines Modell-Auftrags wird jedes Mal erneut gemeldet, wenn der Drucker ohne die Farbe wieder frei wird, während ein anderer Drucker etwas anderes verlangt (knappe Spule, nicht zuordenbares Filament) | schwer, gefixt: der Mangel wird nur vergessen, wenn der Grund die Farbe ohne Vermerk nennt oder der Auftrag geschickt wurde | `63f452dd4` |
| (c) Endpunkte: gleiche Anzahl Datenbankzugriffe bei 20 und 200 Aufträgen, gelöschte Drucker/Aufträge im Scheduler-Zustand ohne Absturz | nichts Ernstes, Tests übernommen | `43987bfac` |
| (c) Durchlauf während einer Abfrage kann die Liste für eine Aktualisierung ungenau machen | gering, nicht gefixt | – |
| (d) Frontend: Doppelklick sendet einen Start, verschwundener Auftrag schliesst die offene Frage | nichts Ernstes, Tests übernommen | `43987bfac` |
| (d) Spulen-Auswahl eines „Any“-Eintrags schliesst sich, wenn der älteste Auftrag startet; Frage vor „Print anyway“ nennt den Auftrag nicht; abgelehnter Start zeigt englischen Servertext | gering, nicht gefixt | – |

Tests nach der Runde: Backend-Auswahl 4523 bestanden.

## Runde 26

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Backend: Reihenfolge der Route stimmt in allen Modi mit dem Durchlauf überein | nichts Ernstes | – |
| (a)/(c) Load-Einträge folgen mit „Shortest job first“ weiter der Position (welcher Auftrag den Eintrag eröffnet, wer in „more“ fällt) | gering, nicht gefixt (keine falsche Zuteilung) | – |
| (a)/(d) `_names_told_shortage` prüft per Teilzeichenkette („PLA Red“ in „PLA Red Orange“) | gering, nicht gefixt | – |
| (b) Endpunkte: Bereiche, Rechte, Schema und 409-Pfade | nichts Ernstes | – |
| (b) 409 eines Starts ohne Drucker kann Drucker ausserhalb des eigenen Bereichs nennen (wie schon der Wartetext in `GET /queue`) | gering, nicht gefixt | – |
| (c) Frontend: gelisteter Drucker ohne AMS-Bild bekam kein „Print anyway“ | schwer, gefixt | `0060233ee` |
| (c) Titel nennt dann den Drucker des Bildes statt des gelisteten | gering, nicht gefixt (der Knopf nennt den Drucker) | – |
| (d) Out of Stock bei zwei ausverkauften Farben, wenn Drucker mit je anderem Mangel abwechselnd frei werden | schwer, gefixt: gemeldete Knappheit als Vereinigung, Teilmengen still | `51f67d2fd` |

Tests nach der Runde: Frontend To-do 418 bestanden.

## Runde 27

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Backend: Reihenfolge, Reservierungen, Prepare, Print anyway gegen Start-Route | nichts Ernstes | – |
| (a) Fester Auftrag, dessen Ersteller den Zugriff verlor, kann einen Durchlauf lang aus altem Halt „Print anyway“ zeigen | gering, nicht gefixt (der Durchlauf schickt nichts) | – |
| (b) Endpunkte: Bereiche, Namen, Schema, 400/409 | nichts Ernstes | – |
| (c) Frontend: Fuzz mit 1500 Nutzlasten, keine doppelten oder fehlenden Knöpfe | nichts Ernstes | – |
| (d) Out of Stock nach jedem abgelehnten Upload erneut (Zuordnung leerte den Grund, der Mangel galt als vorbei) | schwer, gefixt: vergessen nur bei Nachschub; ein geschickter Auftrag fällt aus pending heraus | `c1efbf5f1` |
| (d) Ein fehlgeschlagener Lagerabruf lässt den Mangel einmal vergessen | gering, nicht gefixt | – |

Tests nach der Runde: Backend-Auswahl 4525 bestanden.

## Runde 28

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Auftrag nur mit knapper Spule landet hinter einem geschlossenen Load-Eintrag in „more“ und hat kein „Print anyway“ | schwer, gefixt: er steht im Eintrag | `54be07fa3` |
| (a) Geplanter, bereitgestellter Auftrag verliert seinen Grund; knapper Drucker geht nach dem Durchlauf offline | gering, nicht gefixt | – |
| (b) Endpunkte: Bereiche, Namen, Schema, PostgreSQL | nichts Ernstes | – |
| (b) Bereitgestellter Auftrag ohne Drucker und Modell bekommt eine Gruppe ohne Namen (auch auf `farm`) | gering, nicht gefixt | – |
| (c) Frontend: alle übrigen Aktionen mit 60 Nutzlasten, Rechte wie im Backend | nichts Ernstes | – |
| (c) „Switch on again“ kann einen anderen Stecker wählen als der Scheduler; doppeltes „Plate is clear“; Edit-Dialog auf gestartetem Auftrag; Spoolman-Status unlesbar blendet Zuweisen aus; Configure-Farbe ohne Alpha; „New spool“ im Picker leer | gering, nicht gefixt | – |
| (d) Upload länger als ein Durchlauf: der Durchlauf vergass alles Gemeldete des Auftrags, nach der Ablehnung kamen Out of Stock und „Job wartet“ erneut | schwer, gefixt | `bb2d9ae9e` |

Tests nach der Runde: Backend-Auswahl 4631 bestanden, Frontend To-do 418 bestanden.

## Runde 29

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a)/(b) Ein zweiter Auftrag im Eintrag eines „Any“-Auftrags nahm dessen andere Drucker weg: kein „Print anyway“ mehr auf dem freien Drucker mit knapper Spule | schwer, gefixt: der Knopf wird dort mit Namen angeboten | `294c1b3d7` |
| (a) Knapper Auftrag im Modell-Eintrag zeigt keinen Slot (Bild ohne seine Spule) | gering, mit dem nächsten Fund behoben | `71dffd74c` |
| (b) Liste und Start-Route stimmen für die neue Form überein (Integrationstest) | nichts Ernstes | `294c1b3d7` |
| (c) Knapper Auftrag hinter geschlossenem Eintrag: Eintrag und Bild nannten die knappe Spule nicht, die Zeile las sich wie eine Farbe zum Laden | schwer, gefixt | `71dffd74c` |
| (c) Einzelner „Print anyway“ in einem Eintrag mit mehreren Aufträgen nennt den Auftrag nicht | gering, gefixt | `aa9b39cd2` |
| (c) Titel eines gemischten Eintrags zählt die zu ersetzende Spule mit („Load 2 filaments“) | gering, nicht gefixt | – |
| (d) Einziger Auftrag im Upload: der leere Durchlauf löschte die gemeldeten knappen Spulen, nach der Ablehnung kam die Meldung erneut | schwer, gefixt | `75883ef62` |
| (d) „Printer idle: waiting for filament“ nach jedem abgelehnten Upload erneut (auch vor diesem Zweig) | schwer, gefixt: der Stillstand endet erst, wenn der Upload durch ist | `75883ef62` |
| (d) Watchdog-Rückfall (Drucker startet nie) meldet höchstens zweimal erneut | gering, nicht gefixt | – |

Tests nach der Runde: Backend-Auswahl 4643 bestanden, Frontend To-do 421 bestanden, tsc und eslint sauber.

## Runde 30

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Zusammengeführte knappe Spule ohne Slot (laufender Druck hält sie) liess jeden späteren Auftrag in „more“ fallen | schwer, gefixt: `unplaced` neu gezählt | `fcdab63d1` |
| (b) Endpunkte: jedes namentlich angebotene „Print anyway“ startet dort, wo es angeboten wird; Bereich ohne fremde Namen | nichts Ernstes, Test übernommen | `297a70f32` |
| (b) Drucker geht nach dem Durchlauf offline; Kostenstellen-Budget kann einen angebotenen Start ablehnen | gering, nicht gefixt | – |
| (c) Frontend: knapp 3000 Nutzlasten, keine fehlenden, doppelten oder falsch beschrifteten Knöpfe | nichts Ernstes | – |
| (c) Zwei Kopien derselben Datei in einem Eintrag tragen gleiche Beschriftung | gering, nicht gefixt | – |
| (d) Stillstand wurde gehalten, sobald irgendwo etwas gesendet wurde: ein neuer Stillstand mit demselben Filament wurde nie gemeldet | schwer, gefixt: nur solange ein eigener Auftrag des Druckers gesendet wird | `e68b1f1b5` |
| (d) SQLite vergibt die Nummer eines gelöschten letzten Auftrags neu: der Stillstand kann für einen Upload lang gehalten werden | gering, nicht gefixt | – |

Tests nach der Runde: Backend-Auswahl 4972 bestanden.

## Runde 31

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Backend: Neuberechnung von `unplaced` kann nie kleiner werden; Eigenschaftsprüfung über 4000–6000 Farmen (jeder Auftrag genau einmal, Print anyway vorhanden, Reihenfolge) | nichts Ernstes | – |
| (b) „Print anyway“ für einen knappen Auftrag mit Druckeralternativen (#671) tat nichts: 200 ohne Frage, der nächste Durchlauf hielt ihn wieder | schwer, gefixt: Frage nach den knappen Spulen des letzten Durchlaufs | `5658ef940` |
| (c) Knappe Spule in Auftrags-Chips und in der „more“-Zeile las sich wie eine Farbe zum Laden (auch doppelt) | mittel, gefixt: „Not enough …“ | `551de975b` |
| (c) „Any“-Eintrag nur mit knappen Spulen heisst „Load filament on …“ | gering, nicht gefixt (bräuchte neuen Text in allen Sprachen) | – |
| (d) Leerer Durchlauf während eines Uploads löschte den Stillstand: nach der Ablehnung erneut gemeldet | schwer, gefixt | `e0efa55a6` |
| (d) Drucker mit zwei Aufträgen, einer abgelehnt: gemeldete Filamente schrumpften, danach erneut gemeldet | schwer, gefixt | `e0efa55a6` |
| (d) Neustart plus abgelehnter Upload im ersten Durchlauf meldet einmal erneut | gering, nicht gefixt | – |

Tests nach der Runde: Backend-Auswahl 5053 bestanden, Frontend To-do 423 bestanden.

## Runde 32

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) „Nur wenn der vorige Druck gelang“: ein freier Drucker mit fehlgeschlagenem letztem Druck ersetzte den Wartegrund und verwarf die Filament-Holds der anderen Drucker des Modells (kein To-do-Eintrag, kein Print anyway) | schwer, gefixt | `f7a708f7a` |
| (a) Freigabe eines knappen Modell-Auftrags verschob ihn auf einen Drucker mit fehlgeschlagenem letztem Druck, dort wurde er übersprungen | mittel, gefixt | `f7a708f7a` |
| (b) Frage beim Start eines Auftrags mit Druckeralternativen nannte „Slot 0“ und zeigte gepoolte Spulen getrennt | mittel, gefixt: Slotname wie die To-do-Liste, eine Zeile je Filament | `d0793fd66` |
| (b) Print anyway auf der Warteschlangenseite für einen Auftrag mit Alternativen, auf einem Drucker knapp, auf dem anderen ohne Filament | gering, schon vorher so, nicht gefixt | – |
| (c) Frontend: 1600 Nutzlasten gerendert, alle Print-anyway-Knöpfe geprüft; „Not enough …“ in allen Sprachen | nichts Ernstes | – |
| (c) Knappe Spule ohne Traydaten heisst „Slot 0“; „more“-Zeile kann leer sein, wenn dieselbe Farbe einmal mit, einmal ohne Lagerhinweis vorkommt | gering, nicht gefixt | – |
| (d) Neue Farbe während ein Auftrag unterwegs ist, danach abgelehnter Upload: Drucker einmal erneut gemeldet | gering, gefixt (billig) | `4ed67acba` |

Tests nach der Runde: Backend-Auswahl 5223 bestanden, Idle/Meldungen 358 bestanden, Frontend To-do 424 bestanden.

## Runde 33

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a)+(d) Seit `f7a708f7a` hiess ein freier Drucker mit fehlgeschlagenem letztem Druck neben einer Filament-Wartezeit „Busy“; das Resume-Banner der Warteschlange fehlte | schwer, gefixt: eigene Klausel „Last print failed: …“, Banner und Modell-Trennung erkennen sie | `1f43cba70` |
| (a) Knapper oder farbloser freier Drucker mit fehlgeschlagenem letztem Druck bekam einen Filament-Hold und „Print anyway“; dort gebunden wurde der Auftrag übersprungen (schon vorher so) | schwer, gefixt: freie Drucker werden vor dem Matcher geprüft und ausgelassen | `1f43cba70` |
| (a) Einschalten per Smart Plug fragt den letzten Druck nicht; Weckzweig zeigt einen Durchlauf lang Holds neben altem Grund | gering, nicht gefixt | – |
| (b) Endpunkte: Bereich, 409-Form, gepoolte Spule mit unbekannter Menge | nichts Ernstes, Tests übernommen | `9c294067c` |
| (b)+(c) Startfrage eines „Any“- oder festen Auftrags nennt den Dateislot („Slot 1“), die Frage mit Alternativen den AMS-Slot | gering, nicht gefixt (Text) | – |
| (b) Frage mit Alternativen liest Holds des letzten Durchlaufs (bis 30 s alt) | gering, nicht gefixt | – |
| (c) „needs unknown g“ praktisch unerreichbar | gering, nicht gefixt | – |
| (d) Wechsel zwischen Gate-Grund und Filament-Wartezeit: kein Meldungssturm | nichts Ernstes, Test übernommen | `1f43cba70` |

Tests nach der Runde: Backend-Auswahl 5249 bestanden, Frontend (To-do, Start, Warteschlange, Utils) 1586 bestanden.

## Runde 34

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a)+(d) Vorprüfung nahm auch Drucker, die offline sind oder ausserhalb der Warteschlange drucken: Grund wurde „The last print failed on every free matching printer“ (Offline/Busy verloren, Meldung während die ganze Farm druckt) | schwer, gefixt: nur verbundene, nicht druckende Drucker (gesperrte und trocknende eingeschlossen) | `01dcca898` |
| (b) Gesperrter (Interlock) oder trocknender Drucker mit fehlgeschlagenem letztem Druck bekam weiter einen Hold und Print anyway; dort gebunden wurde der Auftrag übersprungen | schwer, gefixt | `01dcca898` |
| (d) Gate-Satz verdrängte Plate changer empty und Offline; Wechsel zwischen Klausel und Gate-Satz meldete erneut | mittel, gefixt: Satz nur, wenn nichts ausser fehlgeschlagenen und druckenden Druckern eines Modells genannt ist; gleiche Art | `01dcca898` |
| (b)+(c) Resume-Banner bei Auftrag mit Druckeralternativen gab das falsche Modell frei | schwer, gefixt: Modell aus dem Teil „<Modell>: … Last print failed“ | `2a9b868e3` |
| (c) Bannertext „last print failed on every free …“ übertreibt neben einer Filament-Wartezeit | gering, nicht gefixt (Text in allen Sprachen) | – |
| (a) Vorprüfung kostet eine Abfrage je Drucker und Auftrag mit „nur nach Erfolg“ pro Durchlauf | gering, nicht gefixt | – |

Tests nach der Runde: Backend-Auswahl 5263 bestanden (2 rote Tests hatten eine Matcher-Attrappe ohne die neue Klausel; Attrappe angepasst, 9 bestanden), Frontend 1617 bestanden.

## Runde 35

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (d) Seit `01dcca898` ging ein ausgeschalteter Drucker mit fehlgeschlagenem letztem Druck wieder durch den Offline-Zweig: Filament-Wartezeit samt Meldung und Idle-Uhr, oder „Offline“ als neue Bitte bei jedem Ausschalten | schwer, gefixt: auch ausgeschaltete werden ausgelassen und als „Last print failed“ genannt, gelten aber nicht als frei | `22e381735` |
| (b) Start mit Drucker band einen Modell-Auftrag an einen Drucker mit fehlgeschlagenem letztem Druck; der nächste Durchlauf übersprang ihn | schwer, gefixt: 409 „resume the printer first“ | `cae1e608b` |
| (a) Vom Scheduler gebundener (gestagter) Modell-Auftrag wurde nach einem Fehldruck auf seinem Drucker übersprungen, obwohl ein anderer frei war | schwer, gefixt: Auftrag geht zurück an sein Modell | `cae1e608b` |
| (b) To-do-Liste kann bis zum nächsten Durchlauf Print anyway auf einem eben fehlgeschlagenen Drucker anbieten | gering, nicht gefixt (Start antwortet jetzt 409 mit Text) | – |
| (a) Prepare-Zeilen und Slot-Hinweise beachten das Gate nicht | gering, nicht gefixt | – |
| (c) Frontend: Bannermodell für alle Grundformen geprüft | nichts Ernstes, Tests übernommen | `8c68ca27d` |
| (c) Grund ohne Etikett bei Alternativen, deren andere Datei im Papierkorb liegt, landet unter `target_model` | gering, nicht gefixt | – |

Tests nach der Runde: Backend-Auswahl 5271 bestanden, Frontend 1627 bestanden.

## Runde 36

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a)+(d) Rückgabe eines gebundenen Modell-Auftrags kam erst nach den Prüfungen des Druckers: Auftrag wartete auf Plattenbestätigung oder Einschalten des fehlgeschlagenen Druckers (Meldung „Offline“/Platte, Drucker per Smart Plug eingeschaltet), obwohl ein anderer frei war | schwer, gefixt: Rückgabe vor allen Druckerprüfungen und vor dem Staging, nie während des Sendens | `15cd7c210` |
| (a) Gebundener Auftrag mit Druckeralternativen wurde weiter übersprungen | gering, gefixt | `15cd7c210` |
| (b) Gestagter Auftrag auf eben fehlgeschlagenem Drucker zeigte weiter „Load filament“ dort | gering, gefixt | `15cd7c210` |
| (b) Start mit eigenem Drucker (nur per API) bekommt kein 409; Resume weckt den Scheduler nicht | gering, nicht gefixt | – |
| (c) Auftrag, den nur „last print failed“ aufhält, erscheint nicht in der To-do-Liste; Resume-Banner nur im Queue-Tab, To-do sagt „Nothing to do“ | offen: neue Eintragsart wäre eine Produktentscheidung, dem Nutzer vorgelegt | – |
| (d) Freigegebener Auftrag: eine Zuweisungsmeldung, keine Wartemeldung; Drucker an/aus: eine Meldung | nichts Ernstes, Tests übernommen | `15cd7c210` |

Tests nach der Runde: Backend-Auswahl 5405 bestanden.

## Runde 37

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (b) Rückgabe an das Modell löschte „Auf manuellen Start warten“, das der Nutzer gesetzt hatte: Auftrag druckte ohne Start auf einem anderen Drucker | schwer, gefixt: nur ein Halt des Schedulers für eine Spule dort endet mit dem Drucker | `6d9eabdd0` |
| (a) Rückgabe verwarf Print anyway und die Düsenzuordnung (nicht Rack-Modelle) | gering, gefixt: bleiben, wie bei der Rückgabe nach abgelehntem Upload; Print anyway auf den gestagten Drucker (knappe Spule dort) geht weiter mit dem Drucker | `6d9eabdd0` |
| (c)+(d) Zwangsfarbe nur auf einem Drucker mit fehlgeschlagenem letztem Druck: Grund und Meldung „No matching material/color“ ohne „Last print failed“, der Nutzer soll Farbe woanders laden | schwer, gefixt: Grund nennt „Last print failed: …“ | `a0ffab700` |
| (c) Bekannter geringer Fund: `model_job_filament_deficit` nennt die knappe Spule eines fehlgeschlagenen Druckers | gering, nicht gefixt | – |
| (d) Freigegebener, für eine Farbe gestagter Auftrag meldet die Farbe einmal erneut (Modus aus) | gering, nicht gefixt (seltene Folge) | – |
| (d) Freigegebener Auftrag wartet einen Durchlauf; `forget_job` weckt den Scheduler | gering, nicht gefixt | – |
| Entscheidung des Nutzers (Option B) zu Runde 36 (c): neuer To-do-Eintrag „Last print failed“ je Drucker mit Resume | gebaut | `b45f8fa70` |

Tests nach der Runde: Backend-Auswahl 5419 bestanden, Frontend (To-do, Queue, Utils) 1625 bestanden, tsc, ESLint, `check:i18n` grün.

## Runde 38

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a)+(b) Gebundener Modell-Auftrag, auf seinem Drucker gestagt, weil dort ein Filament fehlt: Print anyway beim Start ohne Drucker galt nicht für diesen Drucker; schlug dessen letzter Druck fehl, druckte der Auftrag woanders ohne jede Filamentprüfung | schwer, gefixt: Start bindet Print anyway an den Drucker jedes dort wartenden Modell-Auftrags | `512fdee88` |
| (b)+(c) Resume weckte den Scheduler nicht: Eintrag „Last print failed“ und Resume blieben bis zum nächsten Durchlauf, zweiter Tipp meldete „0“ | gering, gefixt: beide Resume-Endpunkte wecken den Scheduler | `aa91e4b0d` |
| (c) Escape in der Resume-Rückfrage schloss das ganze To-do-Panel; Neuladen konnte die Rückfrage entfernen | gering, gefixt | `289c28225` |
| (c) Spanisch sagte „letzter Auftrag“ statt „letzter Druck“ | gering, gefixt | `289c28225` |
| (a) Bearbeiteter Auftrag blieb bis zum nächsten Durchlauf im Eintrag „Last print failed“ | gering, gefixt | `289c28225` |
| (a)+(d) Klausel „Last print failed“ bei Zwangsfarbe nennt auch fehlgeschlagene Drucker ohne diese Farbe; der Eintrag bietet dann Resume, das den Auftrag nicht freigibt | gering, nicht gefixt (die Fächer dieser Drucker werden nicht gelesen; Kommentar richtiggestellt) | – |
| (a) Nach der Rückfall-Logik bei „Loaded filament first“ fehlt der Eintrag einen Durchlauf lang | gering, nicht gefixt | – |
| (d) Freigabe und Resume: keine doppelte und keine verlorene Meldung in allen Modi | nichts Ernstes, Test übernommen | `aa91e4b0d` |

Tests nach der Runde: Backend-Auswahl 5445 bestanden, Frontend (To-do, Queue, Utils) 1627 bestanden, tsc, ESLint, `check:i18n` grün.

## Runde 39

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Mit „Loaded filament first“ wartet ein gebundener Modell-Auftrag auf seinem Drucker auf Filament, ohne gestagt zu sein: Print anyway beim Start ohne Drucker galt nicht für diesen Drucker; schlug dessen letzter Druck vor dem nächsten Durchlauf fehl, druckte der Auftrag woanders ohne Filamentprüfung | schwer (enges Fenster von etwa einem Durchlauf), gefixt: Start bindet Print anyway auch bei einem Filament-Wartegrund an den Drucker | `6794151f2` |
| (a) Nach Resume zeigte das erste Neuladen den Eintrag „Last print failed“ noch | gering, gefixt: Resume streicht den Drucker sofort aus der Notiz | `6794151f2` |
| (b)+(c) Resume in der To-do-Liste holt auch übersprungene feste Aufträge zurück, die Meldung sagte nur „Gate cleared“ | gering, gefixt: Meldung nennt die zurückgeholten Aufträge wie die Queue-Seite | `de3ccf289` |
| (c) Rückfrage nennt die zurückgeholten festen Aufträge nicht; übersprungene feste Aufträge haben keinen To-do-Eintrag | gering, nicht gefixt (Umfang von Option B: nur wartende Modell-Aufträge) | – |
| (b) Modell-Resume beachtet inaktive Drucker nicht | gering, nicht gefixt (wie der Matcher) | – |
| (b) Resume-Endpunkte: Bereich, Rechte und Wecken | nichts Ernstes, Test übernommen | `de3ccf289` |
| (d) Meldungen nach Print anyway auf einem gehaltenen Modell-Auftrag, Rückgabe nach Upload-Ablehnung oder Fehldruck, Wecken durch Resume | nichts Ernstes, Test übernommen | `de3ccf289` |

Tests nach der Runde: Backend-Auswahl 5467 bestanden, Frontend (To-do, Queue, Utils) 1630 bestanden, tsc, ESLint, `check:i18n` grün.

## Runde 40

| Fund | Bewertung | Commit |
|------|-----------|--------|
| (a) Alle Zustände eines gebundenen Modell-Auftrags bei Print anyway und Rückgabe an das Modell durchgeprüft | nichts Ernstes: ein Print anyway erreicht nur den Drucker, nach dem gefragt wurde; #3210 bleibt | – |
| (a)+(b)+(c)+(d) Modell-Resume liess die Einträge „Last print failed“ bis zum geweckten Durchlauf stehen | gering, gefixt | `a4add1c72` |
| (a)+(b)+(d) Ein laufender Durchlauf schrieb einen eben fortgesetzten Drucker wieder in den Eintrag | gering, gefixt | `a4add1c72` |
| (c) Erfolgsmeldung „0“, wenn ein anderer Nutzer schon fortgesetzt hatte | gering, nicht gefixt (wie die Queue-Seite) | – |
| (d) Wiederholte Fehldrucke und Resume des einzigen Druckers mit der Farbe, beide Modi | nichts Ernstes, Test übernommen | `a4add1c72` |

Keine schwerwiegenden Funde mehr: die Review-Runden sind abgeschlossen.

Tests nach der Runde: Backend-Auswahl 5487 bestanden.
