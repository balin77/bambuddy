/**
 * The SlotPicker's list is portalled to <body>, so it has to sit above the
 * dialog it belongs to. Opened from the To do panel (z-[61]) the Print dialog is
 * lifted to z-[70]; the list stayed at z-[60] and opened behind the panel.
 */

import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { render } from '../utils';
import { SlotPicker } from '../../components/PrintModal/SlotPicker';
import { SlotPickerLayerContext, slotPickerLayerFor } from '../../components/PrintModal/slotPickerLayer';

const OPTIONS = [{ value: '0', label: 'A1: PLA (Black)', rgba: '#000000' }];

async function openList(layer?: number) {
  const picker = <SlotPicker value="" options={OPTIONS} placeholder="-- Select slot --" ariaLabel="Slot" onChange={() => {}} />;
  render(layer === undefined ? picker : <SlotPickerLayerContext.Provider value={layer}>{picker}</SlotPickerLayerContext.Provider>);
  await userEvent.click(screen.getByRole('combobox', { name: 'Slot' }));
  return screen.getByRole('listbox');
}

describe('SlotPicker layer', () => {
  it('opens above the usual Print dialog by default', async () => {
    expect((await openList()).style.zIndex).toBe('60');
  });

  it('opens above a dialog lifted over the To do panel', async () => {
    expect((await openList(slotPickerLayerFor('z-[70]'))).style.zIndex).toBe('71');
  });

  it('keeps z-[60] for the Queue page dialog', () => {
    expect(slotPickerLayerFor('z-50')).toBe(60);
    expect(slotPickerLayerFor('z-[80]')).toBe(81);
  });
});
