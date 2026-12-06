import { createContext } from 'react';

/**
 * The z-index of a SlotPicker's open list. The list is portalled to <body>, so
 * it has to sit above the dialog it belongs to: z-[60] over the Print dialog's
 * usual z-50, one step above a dialog lifted over a panel (the To do panel opens
 * it at z-[70], over its own z-[61]).
 */
export const SlotPickerLayerContext = createContext(60);

/** The list's z-index for a dialog with the overlay class `overlayZIndex` (`z-50`, `z-[70]`). */
export function slotPickerLayerFor(overlayZIndex: string): number {
  const match = /^z-(?:\[(\d+)\]|(\d+))$/.exec(overlayZIndex.trim());
  const dialog = match ? Number(match[1] ?? match[2]) : 50;
  return Math.max(60, dialog + 1);
}
