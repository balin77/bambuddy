/** A model whose printer refused the upload starts its own segment of a cross-model reason (#671). */
import { describe, it, expect } from 'vitest';
import { isShortFilamentWaitingReason } from '../../utils/waitingReason';

describe('MODEL_SEGMENT covers a refused-upload model reason', () => {
  // _collapse_waiting_reasons: X1C's only printer P1 prints and its spool is short
  // (note_busy_short), P1S's printer P3 refused the last upload
  // (_refused_upload_hold_reason, which starts with the printer name).
  it('busy short X1C next to a refused P1S: no Print anyway', () => {
    const reason =
      'X1C: Waiting for filament: P1 (needs more filament) | Busy: P1; ' +
      'P1S: P3 refused to store the file — check its SD card or USB drive. Bambuddy will retry automatically';
    expect(isShortFilamentWaitingReason(reason)).toBe(false);
  });
  it('control: same with P1S plainly busy', () => {
    const reason = 'X1C: Waiting for filament: P1 (needs more filament) | Busy: P1; P1S: Busy: P3';
    expect(isShortFilamentWaitingReason(reason)).toBe(false);
  });
  it('refused P1S with a busy printer too: no Print anyway', () => {
    const reason =
      'X1C: Waiting for filament: P1 (needs more filament) | Busy: P1; ' +
      'P1S: P3 is not accepting files — Bambuddy will retry automatically | Busy: P4';
    expect(isShortFilamentWaitingReason(reason)).toBe(false);
  });
});
