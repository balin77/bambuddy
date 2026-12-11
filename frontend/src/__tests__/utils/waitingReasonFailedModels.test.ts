import { describe, expect, it } from 'vitest';
import { modelsWithFailedLastPrint } from '../../utils/waitingReason';

// Reason shapes the scheduler writes
// (`_find_idle_printer_for_model`, `_collapse_waiting_reasons`).
describe('modelsWithFailedLastPrint', () => {
  it('single model, no label', () => {
    expect(modelsWithFailedLastPrint('Last print failed: P1S-1 | Busy: P1S-2', 'P1S')).toEqual(['P1S']);
  });

  it('single model with a filament wait and the priority suffix', () => {
    const r = 'Waiting for filament: P1S-1 (needs PLA Red); P1S 2 (needs PETG Black) | Last print failed: P1S 3 · priority in 3 h';
    expect(modelsWithFailedLastPrint(r, 'P1S')).toEqual(['P1S']);
  });

  it('plain gate sentence names no clause', () => {
    expect(modelsWithFailedLastPrint('The last print failed on every free matching printer', 'P1S')).toEqual([]);
  });

  it('two models, the failed clause in the second, names with spaces and digits', () => {
    const r =
      'H2D Pro: Waiting for filament: H2D 1 (needs PLA Red); H2D 2 (needs PLA Blue) | Busy: H2D 3; ' +
      'A1 mini: Last print failed: A1 mini 2 | Offline: A1 mini 3';
    expect(modelsWithFailedLastPrint(r, 'H2D Pro')).toEqual(['A1 mini']);
  });

  it('two models, the failed clause in both, priority suffix at the end', () => {
    const r =
      'P1S: Last print failed: P1S-1 | Busy: P1S-2; X1C: Waiting for filament: X1C-1 (needs PLA Red) | ' +
      'Last print failed: X1C-2 · priority in 2 h';
    expect(modelsWithFailedLastPrint(r, 'X1C')).toEqual(['P1S', 'X1C']);
  });

  it('two models, filament entry holding ": " in the first part', () => {
    const r =
      'X1C: Waiting for filament: X1C-1 (needs PLA Basic: Jade White); X1C-2 (needs PETG) | Busy: X1C-3; ' +
      'P1S: Last print failed: P1S-1';
    expect(modelsWithFailedLastPrint(r, 'X1C')).toEqual(['P1S']);
  });

  it('two models, second part a refused upload, failed clause in the first', () => {
    const r =
      'P1S: Last print failed: P1S-1; X1C: X1C-1 is not accepting files — Bambuddy will retry automatically';
    expect(modelsWithFailedLastPrint(r, 'X1C')).toEqual(['P1S']);
  });

  it('two models, second part a plate changer, failed clause in the first', () => {
    const r = 'P1S: Last print failed: P1S-1 | Busy: P1S-2; X1C: Plate changer empty: X1C-1';
    expect(modelsWithFailedLastPrint(r, 'X1C')).toEqual(['P1S']);
  });

  it('two models, second part a no-match with short clause', () => {
    const r =
      'P1S: Last print failed: P1S-1; X1C: No matching material/color. Waiting on PLA Red | ' +
      'Waiting for filament: X1C-1 (needs more filament)';
    expect(modelsWithFailedLastPrint(r, 'X1C')).toEqual(['P1S']);
  });
});
