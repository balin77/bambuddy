/**
 * An "any model" job's short spool, as the scheduler now names it: "Not enough
 * PLA Cotton White on A1 Links: A3 has 68 g, the job needs 236 g" instead of
 * "Waiting for filament: A1 Links (needs more filament)".
 */
import { describe, it, expect } from 'vitest';
import i18n from 'i18next';
import en from '../../i18n/locales/en';
import de from '../../i18n/locales/de';
import {
  formatWaitingReason,
  isBusyOnlyWaitingReason,
  isShortFilamentWaitingReason as s,
  modelsWithFailedLastPrint,
} from '../../utils/waitingReason';

const t = (key: string, o?: Record<string, unknown>) => `<${key}${o ? ':' + JSON.stringify(o) : ''}>`;

const LIVE = 'Not enough PLA Cotton White on A1 Links: A3 has 68 g, the job needs 236 g | Busy: A1 Links, A1 rechts · has priority';

describe('Print anyway on the queue page', () => {
  it('the short printer is the busy one: no', () => {
    expect(s(LIVE)).toBe(false);
    expect(s('Not enough PLA on P1: A1 has 5 g, the job needs 9 g | Busy: P1 (drying), P2')).toBe(false);
    expect(s('Not enough PLA on P1: A1 has 5 g, the job needs 9 g | Busy: P1 (kept free for a job waiting for filament)')).toBe(false);
  });
  it('the short printer is idle: yes', () => {
    expect(s('Not enough PLA Cotton White on A1 Links: A3 has 68 g, the job needs 236 g | Busy: A1 rechts · priority in 3 h')).toBe(true);
    expect(s('Not enough PLA on P1: A1 has 5 g, the job needs 9 g')).toBe(true);
    // A printer named like the start of a busy one is not that one.
    expect(s('Not enough PLA on A1: A1 has 5 g, the job needs 9 g | Busy: A1 rechts')).toBe(true);
  });
  it('two short printers, one of them idle', () => {
    expect(s('Not enough PLA on P1: A1 has 5 g, the job needs 9 g | Not enough PLA on P2: A1 has 7 g, the job needs 9 g | Busy: P1')).toBe(true);
    expect(s('Not enough PLA on P1: A1 has 5 g, the job needs 9 g | Not enough PLA on P2: A1 has 7 g, the job needs 9 g | Busy: P1, P2')).toBe(false);
  });
  it('the other forms of the clause', () => {
    expect(s('Not enough PLA Red in A2 on P1 | Busy: P2')).toBe(true);
    expect(s('Not enough PLA Red in A2 on P1 | Busy: P1')).toBe(false);
    expect(s('Not enough filament on P1 | Busy: P1')).toBe(false);
    expect(s('Not enough filament on P1')).toBe(true);
    expect(s('Not enough PLA in A1 on Prusa on shelf | Busy: Prusa on shelf')).toBe(false);
    expect(s('Not enough PLA in A1 on Prusa on shelf | Busy: P2')).toBe(true);
    expect(s('Not enough PLA on P1: A1 + A2 have 1,234 g, the job needs 2,000 g')).toBe(true);
  });
  it('next to colours to load and a no-match', () => {
    expect(s('Waiting for filament: P2 (needs PLA (Red)) | Not enough PLA Red on P1: A1 has 5 g, the job needs 9 g | Busy: P3')).toBe(true);
    expect(s('No matching material/color. Waiting on PLA (Red) | Not enough PLA Red on P1: A1 has 5 g, the job needs 9 g')).toBe(true);
  });
  it('two models: each reads its own Busy', () => {
    expect(s('X1C: Not enough PLA on P1: A1 has 5 g, the job needs 9 g | Busy: P1; P1S: Busy: P3')).toBe(false);
    expect(s('X1C: Busy: P3; P1S: Not enough PLA on P1: A1 has 5 g, the job needs 9 g | Busy: P4')).toBe(true);
    expect(s('X1C: Busy: P1; P1S: Not enough PLA on P1: A1 has 5 g, the job needs 9 g')).toBe(true);
  });
  it('a reason saved in the old words is still read', () => {
    expect(s('Waiting for filament: A1 Links (needs more filament) | Busy: A1 Links, A1 rechts · has priority')).toBe(false);
    expect(s('Waiting for filament: A1 Links (needs more filament) | Busy: A1 rechts')).toBe(true);
  });
  it('is not busy-only', () => {
    expect(isBusyOnlyWaitingReason('Not enough PLA on P1: A1 has 5 g, the job needs 9 g | Busy: P1')).toBe(false);
  });
  it('a short clause starts a model part', () => {
    expect(modelsWithFailedLastPrint('X1C: Last print failed: P2; P1S: Not enough PLA on P3: A1 has 5 g', 'P1S')).toEqual(['X1C']);
  });
  it('a failed last print on the second model is still found', () => {
    expect(modelsWithFailedLastPrint('X1C: Not enough PLA on P1: A1 has 5 g, the job needs 9 g; P1S: Last print failed: P2', 'X1C')).toEqual(['P1S']);
  });
});

describe('rendering', () => {
  it('translates the clause with its parts', () => {
    expect(formatWaitingReason(LIVE, t)).toBe(
      '<queue.waiting.short.hasGramsNeeds:{"filament":"PLA Cotton White","printer":"A1 Links","slots":"A3","remaining":"68","required":"236"}>'
        + ' | Busy: A1 Links, A1 rechts · <queue.waiting.hasPriority>',
    );
  });
  it('the other forms', () => {
    expect(formatWaitingReason('Not enough PLA on P1: A1 + A2 have 1,234 g', t)).toBe(
      '<queue.waiting.short.haveGrams:{"filament":"PLA","printer":"P1","slots":"A1 + A2","remaining":"1234"}>',
    );
    expect(formatWaitingReason('Not enough PLA Red in A2 on P1', t)).toBe(
      '<queue.waiting.short.in:{"filament":"PLA Red","printer":"P1","slots":"A2"}>',
    );
    expect(formatWaitingReason('Not enough filament on P1', t)).toBe(
      '<queue.waiting.short.plain:{"filament":"filament","printer":"P1"}>',
    );
  });
  it('a printer name with a colon', () => {
    expect(formatWaitingReason('Not enough PLA on Lab: P1: A1 has 5 g, the job needs 9 g', t)).toContain('"printer":"Lab: P1"');
  });
  it('next to a colour clause, and on the second model', () => {
    expect(formatWaitingReason('Waiting for filament: P2 (needs PLA (Red)) | Not enough PLA Red on P1: A1 has 5 g, the job needs 9 g', t)).toBe(
      '<queue.waiting.filament:{"what":"P2 (needs PLA (Red))"}>'
        + ' | <queue.waiting.short.hasGramsNeeds:{"filament":"PLA Red","printer":"P1","slots":"A1","remaining":"5","required":"9"}>',
    );
    expect(formatWaitingReason('X1C: Busy: P3; P1S: Not enough PLA on P1: A1 has 5 g, the job needs 9 g', t)).toBe(
      'X1C: Busy: P3; P1S: <queue.waiting.short.hasGramsNeeds:{"filament":"PLA","printer":"P1","slots":"A1","remaining":"5","required":"9"}>',
    );
  });
  it('reads in English as the scheduler wrote it, and in German', async () => {
    const i = i18n.createInstance();
    await i.init({ lng: 'en', resources: { en: { translation: en }, de: { translation: de } }, interpolation: { escapeValue: false } });
    const english = formatWaitingReason(LIVE, i.t.bind(i) as never);
    expect(english.replace(/\u00a0/g, ' ')).toBe(
      'Not enough PLA Cotton White on A1 Links: A3 has 68 g, the job needs 236 g | Busy: A1 Links, A1 rechts · has priority',
    );
    await i.changeLanguage('de');
    expect(formatWaitingReason(LIVE, i.t.bind(i) as never).replace(/\u00a0/g, ' ')).toBe(
      'Nicht genug PLA Cotton White auf A1 Links: A3 hat noch 68 g, der Auftrag braucht 236 g | Busy: A1 Links, A1 rechts · hat Vorrang',
    );
  });
});
