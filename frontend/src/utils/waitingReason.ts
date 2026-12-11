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

// A model job's short spool, one clause per printer and filament
// (print_scheduler._short_wait_clauses, in the words of
// _describe_deficit_for_notification): "Not enough PLA Lava Red on P1: A2 has
// 12 g, the job needs 40 g", "Not enough PLA Lava Red on P1: A2 has 12 g",
// "Not enough PLA Lava Red in A2 on P1" or "Not enough PLA Lava Red on P1".
// It never holds "; ", so it runs to the next "; <model>: " or the end.
const SHORT_LEAD = 'Not enough ';
const SHORT_CLAUSE = /(^|; )((?:[^;]*?: )?)Not enough (.*?)(?=; [^;:|]+: |$)/gs;
const SHORT_GRAMS = /^Not enough (.+?) on (.+): (.+?) (has|have) ([\d,]+) g(?:, the job needs ([\d,]+) g)?$/s;
// Slot labels never hold " on ", a printer name may.
const SHORT_IN = /^Not enough (.+?) in (.+?) on (.+)$/s;
const SHORT_PLAIN = /^Not enough (.+?) on (.+)$/s;

interface ShortClause {
  filament: string;
  printer: string;
  slots?: string;
  pooled?: boolean;
  remaining?: string;
  required?: string;
}

/** A short-spool clause's parts, or null for text that is not one. */
function parseShortClause(clause: string): ShortClause | null {
  let m = SHORT_GRAMS.exec(clause);
  // Grams as plain digits: the scheduler's thousands comma reads as a decimal one in most languages.
  const grams = (g?: string) => g?.replace(/,/g, '');
  if (m) return { filament: m[1], printer: m[2], slots: m[3], pooled: m[4] === 'have', remaining: grams(m[5]), required: grams(m[6]) };
  m = SHORT_IN.exec(clause);
  if (m) return { filament: m[1], printer: m[3], slots: m[2] };
  m = SHORT_PLAIN.exec(clause);
  return m ? { filament: m[1], printer: m[2] } : null;
}

function translateShortClause(clause: string, t: Translate): string {
  const c = parseShortClause(clause);
  if (!c) return clause;
  const values = { filament: c.filament, printer: c.printer, slots: c.slots, remaining: c.remaining, required: c.required };
  if (c.remaining === undefined) return t(c.slots === undefined ? 'queue.waiting.short.plain' : 'queue.waiting.short.in', values);
  const key = `${c.pooled ? 'have' : 'has'}Grams${c.required === undefined ? '' : 'Needs'}`;
  return t(`queue.waiting.short.${key}`, values);
}

const translateClauses = (t: Translate) => (part: string): string =>
  part === SOURCE_TRASHED_REASON
    ? t('queue.waiting.sourceTrashed')
    : part
        .replace(CLAUSE, (_m, lead: string, label: string, prefix: string, what: string) =>
          `${lead}${label}${t(prefix === FILAMENT_PREFIX ? 'queue.waiting.filament' : 'queue.waiting.noMatch', { what })}`,
        )
        .replace(SHORT_CLAUSE, (_m, lead: string, label: string, rest: string) =>
          `${lead}${label}${translateShortClause(`${SHORT_LEAD}${rest}`, t)}`,
        );

type Translate = (key: string, options?: Record<string, unknown>) => string;

/**
 * Render the scheduler's English `waiting_reason` in the user's language (#3587).
 *
 * Wire format: " | "-separated parts, optionally followed (at the very end of
 * the whole string) by " · priority in N h" or " · has priority". Only the
 * "Waiting for filament: " prefix, the short-spool clause ("Not enough ...")
 * and that suffix are translated; every other part (Busy, offline, matcher
 * text) stays as the backend wrote it.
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
// words it on a job's own printer (`_describe_deficit`): "PLA (20 g left, needs
// 300 g)" or "PLA (needs 300 g)". A printer of an "any model" job has a clause of
// its own ("Not enough PLA on P1: ...", SHORT_CLAUSE above); reasons saved
// before it read "P1 (needs more filament)" (`_SHORT_FILAMENT_NEED`) and are
// still read so. A filament not loaded at all reads "PLA #FFFFFF" or
// "P1 (needs PLA #FFFFFF)" and is not one.
const SHORT_SPOOL = /\(needs more filament\)|\(\d+ g left, needs \d+ g\)|\(needs \d+ g\)/;

const NEEDS_MORE = ' (needs more filament)';
// Where one model's reason ends and the next "<model>: " begins (#671). Filament
// entries are "; "-joined too and a printer or colour name may hold ": ", so the
// label must be followed by one of the reasons the scheduler writes per model; a
// refused upload starts with the printer's name (`_refused_upload_hold_reason`).
const MODEL_SEGMENT =
  /; (?=[^;:|]+: (?:Busy:|Waiting for filament: |Not enough |Waiting for plate|Waiting on |No matching|No active|No available|Offline|Plate|File was sliced|The last print failed|Last print failed: |[^;:|]+ (?:refused |has no file-transfer|is not accepting files)))/;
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
const MODEL_LABEL = /^[^;:|]+: (?=Busy:|Waiting for filament: |Not enough )/;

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
      if (part.startsWith(SHORT_LEAD)) {
        // An "any model" job's short printer, named in the clause.
        const printer = parseShortClause(part)?.printer;
        return printer === undefined ? busy.length === 0 : !printing(printer);
      }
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
