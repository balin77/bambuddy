/** A printer or colour name holding ": " does not split a filament list into model segments (#671). */
import { describe, it, expect } from 'vitest';
import { isShortFilamentWaitingReason } from '../../utils/waitingReason';

describe('printer names with ": " in a model job reason', () => {
  // _find_idle_printer_for_model, one model, both short printers busy (note_busy_short):
  // nothing can start, so no Print anyway.
  it('two busy short printers "Hall: A" and "Hall: B": no Print anyway', () => {
    expect(isShortFilamentWaitingReason(
      'Waiting for filament: Hall: A (needs more filament); Hall: B (needs more filament) | Busy: Hall: A, Hall: B',
    )).toBe(false);
  });
  it('busy short "A" next to busy short "Hall: B": no Print anyway', () => {
    expect(isShortFilamentWaitingReason(
      'Waiting for filament: A (needs more filament); Hall: B (needs more filament) | Busy: A, Hall: B',
    )).toBe(false);
  });
  // Control without ": " in the names.
  it('control: plain names, both busy', () => {
    expect(isShortFilamentWaitingReason(
      'Waiting for filament: A (needs more filament); B (needs more filament) | Busy: A, B',
    )).toBe(false);
  });
  // A forced colour whose name holds ": " (colour_name from the override).
  it('busy short "A" next to "B" missing a colour named "Matte: Black": no Print anyway', () => {
    expect(isShortFilamentWaitingReason(
      'Waiting for filament: A (needs more filament); B (needs PLA (Matte: Black)) | Busy: A',
    )).toBe(false);
  });
});
