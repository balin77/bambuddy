/**
 * "External spool only" in the dialog's matchers (#4128).
 *
 * The cases are shared with the scheduler's test
 * (test_scheduler_external_spool_only_4128.py), so what the dialog shows and
 * what the scheduler sends cannot drift apart.
 */

import { describe, expect, it } from 'vitest';

import type { PrinterStatus, PrintQueueItem } from '../../api/client';
import { computeAmsMapping, externalSpoolStatus } from '../../hooks/useFilamentMapping';
import { externalSpoolSets, filterCompatibleQueueItems } from '../../utils/printer';
import shared from './externalSpoolCases.json';

const resolved = (mapping: number[] | undefined) => (mapping?.some((tray) => tray >= 0) ? mapping : null);

describe('matching for "External spool only" (#4128)', () => {
  it.each(shared.map((c) => [c.name, c] as const))('%s', (_name, c) => {
    const view = externalSpoolStatus(c.status as unknown as PrinterStatus, true);
    expect(resolved(computeAmsMapping({ filaments: c.required }, view))).toEqual(c.mapping);
  });

  it('leaves the status alone without the flag', () => {
    const status = shared[0].status as unknown as PrinterStatus;
    expect(externalSpoolStatus(status, false)).toBe(status);
  });
});

describe('queued jobs on a printer card (#4128)', () => {
  const status = {
    ams: [{ id: 0, tray: [{ id: 0, tray_type: 'PETG', tray_color: 'FF0000FF' }] }],
    vt_tray: [{ id: 254, tray_type: 'PLA', tray_color: '0000FFFF' }],
  } as unknown as PrinterStatus;
  const types = new Set(['PETG', 'PLA']);
  const filaments = new Set(['PETG:ff0000', 'PLA:0000ff']);
  const show = (job: Partial<PrintQueueItem>) =>
    filterCompatibleQueueItems([job as PrintQueueItem], types, filaments, undefined, externalSpoolSets(status)).length === 1;

  it.each([
    ['PETG', false, true],
    ['PETG', true, false],
    ['PLA', true, true],
  ])('%s with the flag %s: %s', (type, external_spool_only, shown) => {
    expect(show({ required_filament_types: [type], external_spool_only })).toBe(shown);
  });

  it('checks a forced colour on the external spool', () => {
    const forced = (type: string, color: string) => [{ slot_id: 1, type, color, force_color_match: true }];
    expect(show({ external_spool_only: true, filament_overrides: forced('PETG', '#FF0000') })).toBe(false);
    expect(show({ external_spool_only: true, filament_overrides: forced('PLA', '#0000FF') })).toBe(true);
  });
});
