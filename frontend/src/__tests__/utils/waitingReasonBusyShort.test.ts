/** Waiting reasons of a busy printer's short spool, as the queue page reads them. */
import { describe, it, expect } from 'vitest';
import { formatWaitingReason, isShortFilamentWaitingReason } from '../../utils/waitingReason';

const t = (key: string, o?: Record<string, unknown>) =>
  ({
    'queue.waiting.filament': `F[${o?.what}]`,
    'queue.waiting.noMatch': `N[${o?.what}]`,
    'queue.waiting.priorityIn': `P[${o?.hours}]`,
    'queue.waiting.hasPriority': 'HP',
  })[key] ?? key;

describe('rendering', () => {
  it('model job, busy and short', () => {
    expect(formatWaitingReason('Waiting for filament: P (needs more filament) | Busy: P · priority in 3 h', t))
      .toBe('F[P (needs more filament)] | Busy: P · P[3]');
  });
  it('pinned job, busy and short', () => {
    expect(formatWaitingReason('Waiting for filament: PLA (20 g left, needs 300 g) | Busy: P1 · has priority', t))
      .toBe('F[PLA (20 g left, needs 300 g)] | Busy: P1 · HP');
  });
  it('no match plus a short printer', () => {
    expect(formatWaitingReason('No matching material/color. Waiting on PLA #FF0000 | Waiting for filament: A1 (needs more filament)', t))
      .toBe('N[PLA #FF0000] | F[A1 (needs more filament)]');
  });
});

// The queue page offers "Print anyway" on a row whenever this is true and
// starts the job with no printer. A job whose short printer prints has none
// to start on, so the button stays off, as in the To do list.
describe('Print anyway on the queue page for a busy short printer', () => {
  it('pinned job: its printer prints', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: PLA (20 g left, needs 300 g) | Busy: P1')).toBe(false);
  });
  it('model job: the only short printer prints', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: A1 rechts (needs more filament) | Busy: A1 rechts')).toBe(false);
  });
  it('model job: a printer named like the start of another is not that printer', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: A1 (needs more filament) | Busy: A1 rechts')).toBe(true);
  });
  it('pinned job on an idle printer keeps it', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: PLA (20 g left, needs 300 g)')).toBe(true);
  });
  it('pinned job short on one spool and lacking another filament', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: PLA (40 g left, needs 120 g); PLA Earth Brown · priority in 38 h')).toBe(false);
  });
  it('a filament not loaded at all is still not short', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: A1 (needs PLA #FFFFFF)')).toBe(false);
  });
  it('still offered for an idle short printer', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: A1 links (needs more filament) | Busy: A1 rechts')).toBe(true);
  });
});
