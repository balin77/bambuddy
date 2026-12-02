# Comment draft for #3648 (runout picture), not posted

One addition I'd like to include in the PR for this issue, since it is the same entry:

When a print paused because a spool **ran out**, the entry shows the AMS picture (#3726) with the empty slot marked and the filament to load above it, the same way a "Load filament" entry does. The filament comes from what the print needs for that slot (the job's AMS mapping or the archive), falling back to what the tray reported. The HMS runout code tells which slot ran out (e.g. `1200230000020001` = AMS Lite slot A4).

Seen on my farm: "Filament ran out" alone did not tell me which spool to grab and where it goes; the picture does. It is additive (`paused.ams_picture`, `paused.filaments`), no migration.
