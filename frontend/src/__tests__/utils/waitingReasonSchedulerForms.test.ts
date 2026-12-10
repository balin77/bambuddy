/** Print anyway on the queue page for waiting reasons as the scheduler writes them. */
import { describe, it, expect } from 'vitest';
import { formatWaitingReason, isShortFilamentWaitingReason } from '../../utils/waitingReason';

const t = (key: string, o?: Record<string, unknown>) => `[${key}${o ? ' ' + JSON.stringify(o) : ''}]`;

describe('AE waiting reasons', () => {
  it('cross-model: short printer of one model printing, other model plate changer empty', () => {
    expect(isShortFilamentWaitingReason(
      'H2S: Waiting for filament: A (needs more filament) | Busy: A; H2C: Plate changer empty: C',
    )).toBe(false);
  });
  it('cross-model: other model has a refused upload after its busy part', () => {
    expect(isShortFilamentWaitingReason(
      'H2S: Waiting for filament: A (needs more filament) | Busy: A; H2C: C2 refused the file transfer — check its access code on the Printers page. Bambuddy will retry automatically | Busy: D',
    )).toBe(false);
  });
  it('cross-model: short printer free in the second model', () => {
    expect(isShortFilamentWaitingReason(
      'H2S: Busy: A; H2C: Waiting for filament: C (needs more filament) | Busy: D · priority in 3 h',
    )).toBe(true);
  });
  it('cross-model: gate wait of one model', () => {
    expect(isShortFilamentWaitingReason(
      'H2S: The last print failed on every free matching printer; H2C: Waiting for filament: Hall: C (needs more filament) | Busy: Hall: C',
    )).toBe(false);
  });
  it('pinned short with unmatched filament next to it gets no Print anyway', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: PLA (20 g left, needs 300 g); PETG Red')).toBe(false);
  });
  it('pinned short while busy gets no Print anyway', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: PLA (20 g left, needs 300 g) | Busy: P1 · has priority')).toBe(false);
  });
  it('formats a cross-model reason with a colon in a printer name without losing text', () => {
    const r = 'H2S: Waiting for filament: Hall: A (needs PLA); B (needs PETG) | Busy: C; H2C: Busy: D · has priority';
    const out = formatWaitingReason(r, t);
    expect(out).toContain('Hall: A (needs PLA)');
    expect(out).toContain('B (needs PETG)');
    expect(out).toContain('H2C: Busy: D');
    expect(out.endsWith('[queue.waiting.hasPriority]')).toBe(true);
  });
});
