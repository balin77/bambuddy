/** Short-spool reasons in the forms the scheduler writes them. */
import { it, expect } from 'vitest';
import { isShortFilamentWaitingReason as s } from '../../utils/waitingReason';
it('offers Print anyway only for reasons the scheduler writes for a short spool alone', () => {
  expect(s('Waiting for filament: PLA Red (20 g left, needs 300 g) · priority in 3 h')).toBe(true);
  expect(s('Waiting for filament: P1 (needs more filament) | Busy: P1 (kept free for a job waiting for filament)')).toBe(false);
  expect(s('Waiting for filament: P1 (needs more filament); P2 (needs PLA #FFFFFF) | Busy: P3 · has priority')).toBe(true);
  expect(s('Waiting for filament: P1 (needs PLA #FFFFFF, more filament)')).toBe(false);
  expect(s('P1S: Waiting for filament: P1 (needs more filament) | Busy: P1; X1C: Waiting for filament: X1 (needs more filament)')).toBe(true);
  expect(s('Waiting for filament: P1 (needs more filament) | Plate changer empty: P2')).toBe(true);
});
