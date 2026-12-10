import { describe, it, expect } from 'vitest';
import { isShortFilamentWaitingReason } from '../../utils/waitingReason';

// Reasons as print_scheduler writes them for a busy printer whose spool is short.
describe('isShortFilamentWaitingReason against scheduler formats', () => {
  it('single model, short printer printing: no Print anyway (baseline)', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: A (needs more filament) | Busy: A')).toBe(false);
  });

  it('short printer held by a drying cycle ("Busy: A (drying)") is busy too', () => {
    // print_scheduler.py:6226-6227 notes the short spool, then appends "A (drying)".
    expect(isShortFilamentWaitingReason('Waiting for filament: A (needs more filament) | Busy: A (drying)')).toBe(false);
  });

  it('cross-model reason, busy short model first: printer A printing must not offer Print anyway', () => {
    // _collapse_waiting_reasons joins "<model>: <reason>" with "; " (print_scheduler.py:765).
    const reason = 'P1S: Waiting for filament: A (needs more filament) | Busy: A; X1C: Busy: B';
    expect(isShortFilamentWaitingReason(reason)).toBe(false);
  });

  it('cross-model reason, other model first: same answer as the other order', () => {
    const reason = 'X1C: Busy: B; P1S: Waiting for filament: A (needs more filament) | Busy: A';
    expect(isShortFilamentWaitingReason(reason)).toBe(false);
  });

  it('priority suffix after the Busy part (filament_wait_suffix, print_scheduler.py:4801): printer still printing', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: A (needs more filament) | Busy: A · priority in 3 h')).toBe(false);
  });

  it('"has priority" suffix after the Busy part: printer still printing', () => {
    expect(isShortFilamentWaitingReason('Waiting for filament: A (needs more filament) | Busy: A · has priority')).toBe(false);
  });
});
