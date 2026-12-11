/**
 * A short spool in a job's filament chips or in the "N more jobs wait for"
 * line says it is short, not like a colour to load. The backend sends
 * `short: true` there (job filaments of a bundle; `more.filaments` keeps
 * short and missing rows of one filament apart).
 */
import { describe, it, expect, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import { render } from '../utils';
import type { QueueTodo, QueueTodoFilament } from '../../api/client';

vi.mock('../../contexts/AuthContext', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../contexts/AuthContext')>();
  return {
    ...actual,
    useAuth: () => ({
      user: { id: 1, username: 'op', permissions: [] },
      authEnabled: true,
      loading: false,
      isAdmin: false,
      hasPermission: () => true,
      hasAnyPermission: () => true,
      canModify: () => true,
    }),
  };
});

import { QueueTodoList } from '../../components/QueueTodoList';

const f = (type: string, color: string, color_name: string, short = false, trays = false): QueueTodoFilament => ({
  type, color, color_name, no_stock: false, nozzle: null, short,
  short_trays: short && trays ? [{ ams_id: 0, tray_id: 2, remaining_grams: 12 }] : [],
  required_grams: short ? 30 : null,
});
const blackShort = f('ABS', '#000000', 'Black', true, true);
const green = f('PETG', '#00FF00', 'Green');
const whiteMissing = f('PLA', '#FFFFFF', 'White');
const whiteShort = f('PLA', '#FFFFFF', 'White', true);

const todo = {
  count: 1,
  groups: [{
    printer_id: 3, printer_name: 'X1C-3', target_model: null, printer_model: 'X1C',
    entries: [{
      kind: 'load_filament',
      jobs: [
        { id: 3, name: 'Job3', can_start: true, short_only: true, short_only_printer_ids: [3], filaments: [blackShort] },
        { id: 4, name: 'Job4', can_start: true, short_only: false, short_only_printer_ids: [], filaments: [green] },
      ],
      detail: null, printers: [], priority: null, priority_hours: null, plate_capacity: null,
      // The job behind misses PLA White on one filament and is short on it on another.
      more: { count: 1, filaments: [whiteMissing, whiteShort] },
      filaments: [blackShort, green],
      slot_hint: null, ams_picture: null,
    }],
    prepare: [],
  }],
} as unknown as QueueTodo;

describe('short spools in chips', () => {
  it('a job chip of a short spool does not read like a filament to load', () => {
    render(<QueueTodoList todo={todo} />);
    const rows = screen.getAllByTestId('todo-entry-job');
    // The entry's own list says it right ...
    expect(screen.getByTestId('todo-short')).toHaveTextContent('Not enough ABS Black');
    // ... the job's chip says only "ABS Black", like Job4's "PETG Green" to load.
    expect(within(rows[0]).getByTestId('todo-filament-chip')).toHaveTextContent(/Not enough/);
  });

  it('the more line tells a short spool from a missing one', () => {
    render(<QueueTodoList todo={todo} />);
    const chips = within(screen.getByTestId('todo-more')).getAllByTestId('todo-filament-chip');
    const texts = chips.map((c) => c.textContent);
    expect(new Set(texts).size).toBe(texts.length);
  });
});
