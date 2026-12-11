import { describe, it, expect } from 'vitest';
import { isShortFilamentWaitingReason as s, formatWaitingReason } from '../../utils/waitingReason';

describe('waiting reasons the scheduler writes', () => {
  it('pinned busy short spool (hold_busy_short) is not Print anyway', () => {
    expect(s('Waiting for filament: PLA (20 g left, needs 300 g), PETG (needs 40 g) | Busy: X1')).toBe(false);
    expect(s('Waiting for filament: PLA (20 g left, needs 300 g) | Busy: X1 (drying) · priority in 3 h')).toBe(false);
    expect(s('Waiting for filament: PLA (20 g left, needs 300 g) | Busy: X1 (kept free for a job waiting for filament)')).toBe(false);
  });
  it('pinned idle short spool is, with unmatched filament it is not', () => {
    expect(s('Waiting for filament: PLA (20 g left, needs 300 g), PETG (needs 40 g) · has priority')).toBe(true);
    expect(s('Waiting for filament: PLA (20 g left, needs 300 g); PLA Earth Brown, PETG Blue')).toBe(false);
  });
  it('model job: busy short printer no, idle short printer yes, drying form', () => {
    expect(s('Waiting for filament: P1 (needs more filament) | Busy: P1 (drying), P2')).toBe(false);
    expect(s('Waiting for filament: P1 (needs more filament); P2 (needs more filament) | Busy: P1')).toBe(true);
    expect(s('Waiting for filament: P1 (needs more filament) | Busy: P1 (left)')).toBe(true);
    expect(s('Waiting for filament: P1 (needs PLA Red, more filament)')).toBe(false);
  });
  it('two models: each model reads its own Busy', () => {
    const r = 'X1C: Waiting for filament: P1 (needs more filament) | Busy: P1; P1S: Waiting for filament: P3 (needs more filament) | Busy: P4';
    expect(s(r)).toBe(true);
    expect(s('X1C: Waiting for filament: P1 (needs more filament) | Busy: P1; P1S: Busy: P3')).toBe(false);
    expect(s('X1C: Busy: P3; P1S: Waiting for filament: P1 (needs more filament) | Busy: P1')).toBe(false);
    expect(s('X1C: P2 refused the file transfer — x. Bambuddy will retry automatically; P1S: Waiting for filament: P1 (needs more filament)')).toBe(true);
  });
  it('formats the busy short-spool reason', () => {
    const t = (k: string, o?: Record<string, unknown>) => (o ? `${k}(${JSON.stringify(o)})` : k);
    expect(formatWaitingReason('Waiting for filament: PLA (20 g left, needs 300 g) | Busy: X1 · priority in 3 h', t)).toBe(
      'queue.waiting.filament({"what":"PLA (20 g left, needs 300 g)"}) | Busy: X1 · queue.waiting.priorityIn({"hours":"3"})',
    );
  });
});
