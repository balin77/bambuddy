# Übergabe: To-do-Liste, gehaltene Aufträge je Drucker gebündelt (1.12.2026)

Commit `bad4ecc5e` (Branch `wip/todo-bundle-per-printer`, danach auf `farm`).

## Erledigt
- `GET /queue/todo`: die gehaltenen Aufträge eines Druckers sind **ein** Load-Eintrag (`fold_held_jobs` in `backend/app/services/queue_todo.py`). Jeder Filament bekommt einen eigenen Slot (gemeinsame Platzierung über `place_filaments`), Doppelte nur einmal.
- Nur so viele Aufträge, wie passen (Warteschlangen-Reihenfolge); der Rest steht als `more: {count, filaments}` am Eintrag, nicht im Zähler.
- Modell-Aufträge werden auf die Kandidaten-Drucker verteilt (Round Robin unter den freien; Drucker, der das Filament schon bekommt, zuerst). Feste Aufträge bleiben auf ihrem Drucker. Kein Auftrag doppelt.
- Jeder Auftrag im Eintrag hat additiv `filaments` (was er dort braucht).
- Prepare-Zeilen (#3640): gehaltene Aufträge beanspruchen nacheinander je eigene Slots; Filamente des Load-Eintrags werden nicht nochmals gelistet.
- Frontend: Auftragsliste mit Farbpunkten je Auftrag, Zeile „N more jobs wait for: …“, i18n in allen 16 Sprachen. Print anyway im Druckereintrag startet auf diesem Drucker.
- Szenario MiniBobby (7 Aufträge, A3/A4 ersetzbar): 1 Eintrag, Orange → A3, Yellow → A4, `more.count` = 5, Zähler 1.

## Tests
- Backend-Auswahl (todo/prepare/3726/3615/3640/3634/3648): 558 passed, 0 failed (vorher 548, alle grün).
- Frontend: tsc (tsconfig.app.json) ok, eslint ok, check:i18n ok, vitest QueueTodo* 231/231 (unter Last laufen zwei Escape-Tests in `QueueTodoAssignModals` gelegentlich in den 10-s-Timeout; ohne Last grün).

## Offen / Ideen
- Nicht am echten Drucker getestet.
- Prepare reserviert für einen verteilten Modell-Auftrag auch auf dem anderen Kandidaten Slots (vorsichtig, nie falsch).
- Ein Bündel mit mehreren Aufträgen zeigt keine anderen Drucker im Bildumschalter (Absicht).
