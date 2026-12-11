/** Cross-model reasons whose next model says something other than a filament or busy wait (#671). */
import { describe, it, expect } from 'vitest';
import { isShortFilamentWaitingReason } from '../../utils/waitingReason';

describe('cross-model reason, short printer printing', () => {
  // Control: the next model reads "Busy:", the split works.
  it('next model busy: no Print anyway', () => {
    expect(isShortFilamentWaitingReason(
      'X1C: Waiting for filament: X1 (needs more filament) | Busy: X1; P1S: Busy: P2',
    )).toBe(false);
  });
  // _find_idle_printer_for_model: "No active P1S printers configured"; per-model
  // "File was sliced for ...", "The last print failed ...", "No available ...".
  it.each([
    'No active P1S printers configured',
    'No available P1S printers',
    'File was sliced for X1C, which is not compatible with P1S — edit the item and fix its target model',
    'Last print failed: P2',
  ])('next model "%s": X1 prints, so no Print anyway', (other) => {
    expect(isShortFilamentWaitingReason(
      `X1C: Waiting for filament: X1 (needs more filament) | Busy: X1; P1S: ${other}`,
    )).toBe(false);
  });
});
