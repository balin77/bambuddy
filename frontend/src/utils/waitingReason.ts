/**
 * Reading the scheduler's `waiting_reason` (#3074).
 *
 * The backend writes one sentence per held queue item and encodes one bit in
 * its shape: a reason made only of `Busy: ...` clauses means the job starts by
 * itself once a printer frees up, and anything else means somebody has to do
 * something — load filament, switch a printer on, confirm a plate. The
 * scheduler uses that bit to decide whether a hold is worth a notification
 * (`PrintScheduler._is_busy_only`), and the UI needs the same distinction to
 * decide whether a held item still belongs on a forecast.
 *
 * Kept in one place on this side too, so the two halves of the contract are one
 * grep apart.
 */

/** Does this reason mean "waiting its turn", rather than "waiting for you"? */
export function isBusyOnlyWaitingReason(reason: string | null | undefined): boolean {
  if (!reason) return false;
  return reason
    .split(' | ')
    .map(part => part.trim())
    .every(part => part.startsWith('Busy:'));
}

const FILAMENT_PREFIX = 'Waiting for filament: ';
const HAS_PRIORITY_SUFFIX = ' · has priority';
const PRIORITY_IN_SUFFIX = /^(.*) · priority in (\d+) h$/s;

const NO_MATCH_PREFIX = 'No matching material/color. Waiting on ';
// A translatable clause: at the start of a part or after "; " (cross-model
// reasons are "<model>: <reason>" joined by "; "), with an optional model label.
// Its text runs to the next "; <label>: " or the end, because the filament list
// itself is "; "-joined.
const CLAUSE = new RegExp(
  `(^|; )((?:[^;]*?: )?)(${FILAMENT_PREFIX}|${NO_MATCH_PREFIX.replace(/[./]/g, '\\$&')})(.*?)(?=; [^;:|]+: |$)`,
  'gs',
);

// The whole reason of a job whose library file is in the trash (print_scheduler._SOURCE_TRASHED_REASON).
const SOURCE_TRASHED_REASON = 'Source file is in the library trash — restore it or remove the job';

const translateClauses = (t: Translate) => (part: string): string =>
  part === SOURCE_TRASHED_REASON ? t('queue.waiting.sourceTrashed') : part.replace(CLAUSE, (_m, lead: string, label: string, prefix: string, what: string) =>
    `${lead}${label}${t(prefix === FILAMENT_PREFIX ? 'queue.waiting.filament' : 'queue.waiting.noMatch', { what })}`,
  );

type Translate = (key: string, options?: Record<string, unknown>) => string;

/**
 * Render the scheduler's English `waiting_reason` in the user's language (#3587).
 *
 * Wire format: " | "-separated parts, optionally followed (at the very end of
 * the whole string) by " · priority in N h" or " · has priority". Only the
 * "Waiting for filament: " prefix and that suffix are translated; every other
 * part (Busy, offline, matcher text) stays as the backend wrote it.
 */
export function formatWaitingReason(reason: string, t: Translate): string {
  let body = reason;
  let suffix = '';
  if (body.endsWith(HAS_PRIORITY_SUFFIX)) {
    body = body.slice(0, -HAS_PRIORITY_SUFFIX.length);
    suffix = t('queue.waiting.hasPriority');
  } else {
    const m = PRIORITY_IN_SUFFIX.exec(body);
    if (m) {
      body = m[1];
      suffix = t('queue.waiting.priorityIn', { hours: m[2] });
    }
  }
  const text = body
    .split(' | ')
    .map(translateClauses(t))
    .join(' | ');
  return suffix ? `${text} · ${suffix}` : text;
}

// A short spool in a "Waiting for filament: " clause (#3659), as the scheduler
// words it: "P1 (needs more filament)" for a printer of an "any model" job
// (`_SHORT_FILAMENT_NEED`), "PLA (20 g left, needs 300 g)" or "PLA (needs 300 g)"
// on a job's own printer (`_describe_deficit`). A filament not loaded at all
// reads "PLA #FFFFFF" or "P1 (needs PLA #FFFFFF)" and is not one.
const SHORT_SPOOL = /\(needs more filament\)|\(\d+ g left, needs \d+ g\)|\(needs \d+ g\)/;

const NEEDS_MORE = ' (needs more filament)';
// Where one model's reason ends and the next "<model>: " begins (#671). Filament
// entries are "; "-joined too and a printer or colour name may hold ": ", so the
// label must be followed by one of the reasons the scheduler writes per model; a
// refused upload starts with the printer's name (`_refused_upload_hold_reason`).
const MODEL_SEGMENT =
  /; (?=[^;:|]+: (?:Busy:|Waiting for filament: |Waiting for plate|Waiting on |No matching|No active|No available|Offline|Plate|File was sliced|The last print failed|Last print failed: |[^;:|]+ (?:refused |has no file-transfer|is not accepting files)))/;
// The scheduler's LAST_PRINT_FAILED_PREFIX: free printers whose last print
// failed, named next to what else holds the job.
const LAST_PRINT_FAILED_PREFIX = 'Last print failed: ';

/**
 * The models whose free printers a job waits on because their last print
 * failed, as named by a "Last print failed: " clause. A reason for several
 * models (#671) names each model in front of its own part; a reason for one
 * model has no label and is the job's own ``targetModel``.
 */
export function modelsWithFailedLastPrint(reason: string | null | undefined, targetModel: string): string[] {
  if (!reason?.includes(LAST_PRINT_FAILED_PREFIX)) return [];
  const segments = reason.split(MODEL_SEGMENT);
  if (segments.length === 1) return [targetModel];
  return segments
    .filter(segment => segment.includes(LAST_PRINT_FAILED_PREFIX))
    .map(segment => segment.slice(0, segment.indexOf(': ')));
}

// A "<model>: " label in front of a part.
const MODEL_LABEL = /^[^;:|]+: (?=Busy:|Waiting for filament: )/;

/**
 * Does this reason say the job waits because a spool is too short (#3659)?
 *
 * Such a job can be released with "Print anyway", as a staged one can (#1496);
 * one whose filament is not loaded at all cannot. Nor can one whose short
 * printer is printing right now: the scheduler names that spool too, next to
 * "Busy", so it gets loaded in time, but the job has no printer to start on.
 * A short spool in grams is on a pinned job's one printer, so any "Busy" part
 * is that printer.
 */
export function isShortFilamentWaitingReason(reason: string | null | undefined): boolean {
  if (!reason) return false;
  // The priority suffix ends the whole reason, so it would stick to the last
  // printer name; a job with model alternatives (#671) is "<model>: <reason>"
  // per model, "; "-joined: each model's printers are its own.
  const body = reason.endsWith(HAS_PRIORITY_SUFFIX)
    ? reason.slice(0, -HAS_PRIORITY_SUFFIX.length)
    : (PRIORITY_IN_SUFFIX.exec(reason)?.[1] ?? reason);
  return body.split(MODEL_SEGMENT).some(segment => {
    const parts = segment.split(' | ').map(part => part.trim().replace(MODEL_LABEL, ''));
    const busy = parts.filter(part => part.startsWith('Busy:')).map(part => `, ${part.slice('Busy:'.length).trim()}, `);
    // "A (drying)" or "A (kept free …)" is A, held all the same; "A (left)" is another printer.
    const printing = (name: string) =>
      busy.some(list => [`, ${name}, `, `, ${name} (drying)`, `, ${name} (kept free`].some(form => list.includes(form)));
    return parts.some(part => {
      if (!part.startsWith(FILAMENT_PREFIX) || !SHORT_SPOOL.test(part)) return false;
      const entries = part.slice(FILAMENT_PREFIX.length).split('; ');
      return entries.some(entry => {
        if (entry.endsWith(NEEDS_MORE)) return !printing(entry.slice(0, -NEEDS_MORE.length));
        // A pinned job's filaments are all on its one printer: one not loaded
        // at all ("PLA Earth Brown") means it does not wait for a spool only.
        return SHORT_SPOOL.test(entry) && busy.length === 0 && entries.every(other => SHORT_SPOOL.test(other));
      });
    });
  });
}
