// utils/waitingReason.ts against the reason formats print_scheduler.py writes.
import { describe, expect, it } from 'vitest';
import { formatWaitingReason, isBusyOnlyWaitingReason, isShortFilamentWaitingReason } from '../../utils/waitingReason';

const t = (key: string, o?: Record<string, unknown>) => `<${key}${o ? ':' + JSON.stringify(o) : ''}>`;

describe('waiting reason formats', () => {
  it('model job, short idle printer next to busy ones', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: P1 (needs more filament) | Busy: P2 · priority in 3 h')).toBe(true);
  });
  it('model job, short printer that is the busy one', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: P1 (needs more filament) | Busy: P1, P2')).toBe(false);
    expect(isShortFilamentWaitingReason('Waiting for filament: P1 (needs more filament) | Busy: P1 (drying)')).toBe(false);
  });
  it('cross-model join, short on the second model', () => {
    const r = 'H2S: Busy: A | Offline: B; H2C: Waiting for filament: C (needs more filament) · has priority';
    expect(isShortFilamentWaitingReason(r)).toBe(true);
    expect(formatWaitingReason(r, t)).toContain('H2C: <queue.waiting.filament');
    expect(formatWaitingReason(r, t)).toMatch(/<queue\.waiting\.hasPriority>$/);
  });
  it('pinned short spool on its idle printer, and next to Busy', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: PLA (20 g left, needs 300 g) · priority in 2 h')).toBe(true);
    expect(isShortFilamentWaitingReason('Waiting for filament: PLA (20 g left, needs 300 g) | Busy: P1 (kept free for a job waiting for filament)')).toBe(false);
  });
  it('no-match with a short-only printer', () => {
    expect(isShortFilamentWaitingReason('No matching material/color. Waiting on PLA (Red) | Waiting for filament: P1 (needs more filament)')).toBe(true);
  });
  it('busy-only', () => {
    expect(isBusyOnlyWaitingReason('Busy: P1 | Busy: P2 (drying)')).toBe(true);
    expect(isBusyOnlyWaitingReason('Waiting for filament: PLA (20 g left, needs 300 g) | Busy: P1')).toBe(false);
  });
  // Edge: a busy printer whose name starts with the short printer's name and a "(".
  it('idle short "P1" next to a busy printer named "P1 (left)"', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: P1 (needs more filament) | Busy: P1 (left)')).toBe(true);
  });
});
