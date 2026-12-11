/** Waiting reasons as the scheduler writes them: model parts, countdowns, unassigned parts. */
import { describe, it, expect } from 'vitest';
import { formatWaitingReason, isShortFilamentWaitingReason } from '../../utils/waitingReason';

const t = (key: string, o?: Record<string, unknown>) => `[${key}${o ? ' ' + JSON.stringify(o) : ''}]`;

describe('two-model reasons in mode on', () => {
  it('short free printer in first model, countdown at the end', () => {
    const r = 'P1S: Waiting for filament: P1 (needs more filament) | Busy: P2; X1C: Waiting for filament: X1 (needs PLA #FFFFFF) · priority in 3 h';
    expect(isShortFilamentWaitingReason(r)).toBe(true);
    const out = formatWaitingReason(r, t);
    expect(out).toContain('P1S: [queue.waiting.filament {"what":"P1 (needs more filament)"}]');
    expect(out).toContain('; X1C: [queue.waiting.filament {"what":"X1 (needs PLA #FFFFFF)"}]');
    expect(out.endsWith('· [queue.waiting.priorityIn {"hours":"3"}]')).toBe(true);
  });
  it('short printer printing in its own model only', () => {
    const r = 'P1S: Busy: P1; X1C: Waiting for filament: X1 (needs more filament) | Busy: X1 · has priority';
    expect(isShortFilamentWaitingReason(r)).toBe(false);
  });
  it('unassigned model part', () => {
    const r = 'unassigned: Waiting for filament: P1 (needs more filament); X1C: Offline: X1 · priority in 1 h';
    expect(isShortFilamentWaitingReason(r)).toBe(true);
    expect(formatWaitingReason(r, t)).toContain('unassigned: [queue.waiting.filament {"what":"P1 (needs more filament)"}]; X1C: Offline: X1');
  });
  it('refused upload first in a model part, then a short model', () => {
    const r =
      'P1S: P3 has no file-transfer sessions left (421 too many connections) — if this does not clear within a few minutes, restart the printer. Bambuddy will retry automatically | Busy: P4; ' +
      'X1C: Waiting for filament: X1 (needs more filament) · has priority';
    expect(isShortFilamentWaitingReason(r)).toBe(true);
    const out = formatWaitingReason(r, t);
    expect(out).toContain('restart the printer. Bambuddy will retry automatically | Busy: P4; X1C: [queue.waiting.filament');
  });
  it('model race fallback: grams without printer names', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: PLA (20 g left, needs 300 g) · priority in 2 h')).toBe(true);
  });
  it('no-match plus short clause, with model label', () => {
    const r = 'P1S: No matching material/color. Waiting on PLA #FFFFFF | Waiting for filament: P1 (needs more filament); X1C: Busy: X1';
    const out = formatWaitingReason(r, t);
    expect(out).toContain('P1S: [queue.waiting.noMatch {"what":"PLA #FFFFFF"}]');
    expect(out).toContain('X1C: Busy: X1');
  });
});
