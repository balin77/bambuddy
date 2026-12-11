/**
 * An "Any <model>" entry lists two printers (X1C-1, X1C-3), the job
 * waits only for a short spool on both (short_only_printer_ids [1, 3]), but the
 * pass made an AMS picture for X1C-1 only (X1C-3 had no slot hint: e.g. it
 * reported no trays or was not connected at that pass). Payload built by
 * build_todo. X1C-3 is not in short_only_elsewhere (it is a listed printer):
 * it still gets its Print anyway.
 */
import { describe, it, expect, vi } from 'vitest';
import { screen, fireEvent, waitFor } from '@testing-library/react';
import { render } from '../utils';
import type { QueueTodo } from '../../api/client';
import { api } from '../../api/client';

vi.mock('../../contexts/AuthContext', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../contexts/AuthContext')>();
  return {
    ...actual,
    useAuth: () => ({
      user: { id: 1, username: 'op', permissions: [] },
      authEnabled: false, loading: false, isAdmin: true,
      hasPermission: () => true, hasAnyPermission: () => true, canModify: () => true,
    }),
  };
});

import { QueueTodoList } from '../../components/QueueTodoList';

const todo = {"count": 1, "groups": [{"printer_id": null, "printer_name": "X1C", "target_model": "X1C", "printer_model": "X1C", "entries": [{"kind": "load_filament", "jobs": [{"id": 2, "name": "Job2", "can_start": true, "short_only": true, "short_only_printer_ids": [1, 3], "filaments": [{"type": "PLA", "color": "#FFFFFF", "color_name": "White", "no_stock": false, "nozzle": null, "short": true, "short_trays": [], "required_grams": null}]}], "detail": null, "printers": [{"id": 1, "name": "X1C-1"}, {"id": 3, "name": "X1C-3"}], "priority": "in", "priority_hours": null, "plate_capacity": null, "more": null, "filaments": [{"type": "PLA", "color": "#FFFFFF", "color_name": "White", "no_stock": false, "nozzle": null, "short": true, "short_trays": [], "required_grams": null}], "slot_hints": [{"printer_id": 1, "state": "replace", "slots": [{"ams_id": 0, "tray_id": 3, "is_ht": false, "is_external": false, "ams_type": 1, "nozzle": null, "type": "PLA", "color": "#FFFFFF", "tray_info_idx": "", "tray_sub_brands": "", "remaining_grams": null}], "unknown_jobs": 0, "by_nozzle": []}], "ams_pictures": [{"printer_id": 1, "printer_name": "X1C-1", "compact": false, "units": [{"ams_id": 0, "ams_type": 1, "kind": "ams", "nozzle": null, "slots": [{"ams_id": 0, "tray_id": 0, "is_ht": false, "is_external": false, "ams_type": 1, "type": "PLA", "color": "#0000FF", "rgba": "", "extra_colors": "", "effect_type": "", "subtype": "", "color_name": "", "tray_sub_brands": "", "tray_info_idx": "", "remaining_g": null, "remain_percent": null, "rfid": false, "state": "keep", "incoming": null}, {"ams_id": 0, "tray_id": 1, "is_ht": false, "is_external": false, "ams_type": 1, "type": "", "color": "", "rgba": "", "extra_colors": "", "effect_type": "", "subtype": "", "color_name": "", "tray_sub_brands": "", "tray_info_idx": "", "remaining_g": null, "remain_percent": null, "rfid": false, "state": "empty", "incoming": null}, {"ams_id": 0, "tray_id": 2, "is_ht": false, "is_external": false, "ams_type": 1, "type": "", "color": "", "rgba": "", "extra_colors": "", "effect_type": "", "subtype": "", "color_name": "", "tray_sub_brands": "", "tray_info_idx": "", "remaining_g": null, "remain_percent": null, "rfid": false, "state": "empty", "incoming": null}, {"ams_id": 0, "tray_id": 3, "is_ht": false, "is_external": false, "ams_type": 1, "type": "PLA", "color": "#FFFFFF", "rgba": "", "extra_colors": "", "effect_type": "", "subtype": "", "color_name": "", "tray_sub_brands": "", "tray_info_idx": "", "remaining_g": null, "remain_percent": null, "rfid": false, "state": "out", "incoming": {"filament_index": 0, "type": "PLA", "color": "#FFFFFF", "color_name": "White", "required_g": null, "stock_count": null, "forced": false}}], "collapsed": false}], "unplaced": [], "filaments": [{"type": "PLA", "color": "#FFFFFF", "color_name": "White", "no_stock": false, "nozzle": null, "short": true, "short_trays": [], "required_grams": null}]}]}], "prepare": []}]} as unknown as QueueTodo;

describe('listed printer without a picture', () => {
  it('offers Print anyway on every printer in short_only_printer_ids', async () => {
    const calls: (number | undefined)[] = [];
    vi.spyOn(api, 'startQueueItem').mockImplementation(async (_id: number, opts?: { printerId?: number }) => {
      calls.push(opts?.printerId);
      return {} as never;
    });
    render(<QueueTodoList todo={todo} />);
    for (const b of screen.queryAllByTestId('todo-print-anyway')) {
      fireEvent.click(b);
      await waitFor(() => expect(b).not.toBeDisabled());
    }
    await waitFor(() => expect(calls.length).toBeGreaterThan(0));
    expect(new Set(calls)).toEqual(new Set([1, 3]));
  });
});
