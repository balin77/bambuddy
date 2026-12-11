/**
 * Print anyway on a free printer the entry does not show (`short_only_elsewhere`)
 * and job naming. No duplicate button for one job and printer, no missing
 * button, no duplicate React keys.
 */
import { describe, it, expect, vi, afterEach } from 'vitest';
import { screen, fireEvent, within } from '@testing-library/react';
import { render } from '../utils';
import type { QueueTodo, QueueTodoFilament, QueueTodoPicture } from '../../api/client';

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

const f: QueueTodoFilament = { type: 'PLA', color: '#FF0000', color_name: 'Red', no_stock: false, short: true, short_trays: [], required_grams: 10 };

function pic(id: number, name: string): QueueTodoPicture {
  return {
    printer_id: id, printer_name: name, compact: false, unplaced: [], filaments: [f],
    units: [{
      ams_id: 0, ams_type: 2, kind: 'ams_lite', nozzle: null, collapsed: false,
      slots: [{
        ams_id: 0, tray_id: 0, is_ht: false, is_external: false, ams_type: 2, type: 'PLA', color: '#FF0000',
        extra_colors: '', effect_type: '', subtype: '', color_name: 'Red', tray_sub_brands: '', tray_info_idx: '',
        remaining_g: 2, remain_percent: null, rfid: false, state: 'keep', incoming: null,
      }],
    }],
  } as unknown as QueueTodoPicture;
}

const entryBase = {
  kind: 'load_filament', detail: null, priority: null, priority_hours: null, plate_capacity: null, more: null,
  filaments: [f], slot_hints: [],
};

const J = { id: 6, name: 'J', can_start: true, short_only: false, short_only_printer_ids: [2], short_only_elsewhere: [{ id: 2, name: 'X1C-2' }], filaments: [f] };
const J2 = { id: 8, name: 'J2', can_start: true, short_only: false, short_only_printer_ids: [2], short_only_elsewhere: [{ id: 2, name: 'X1C-2' }], filaments: [f] };
const K = { id: 7, name: 'K', can_start: true, short_only: true, short_only_printer_ids: [1], filaments: [f] };

function modelTodo(entry: object): QueueTodo {
  return { count: 1, groups: [{ printer_id: null, printer_name: 'X1C', target_model: 'X1C', printer_model: 'X1C', prepare: [], entries: [{ ...entryBase, ...entry }] }] } as unknown as QueueTodo;
}

const errors: string[] = [];
const spy = vi.spyOn(console, 'error').mockImplementation((...args: unknown[]) => { errors.push(args.map(String).join(' ')); });
afterEach(() => { errors.length = 0; });
const keyWarnings = () => errors.filter((e) => e.includes('same key') || e.includes('unique "key"'));

const labels = () => screen.queryAllByTestId('todo-print-anyway').map((b) => b.getAttribute('aria-label') ?? '');

describe('pinned group with a model job offered on a free printer', () => {
  const todo = {
    count: 1,
    groups: [{ printer_id: 1, printer_name: 'X1C-1', target_model: null, printer_model: 'X1C', prepare: [], entries: [{ ...entryBase, printers: [], ams_picture: null, jobs: [K, J] }] }],
  } as unknown as QueueTodo;
  it('one button each, J named with X1C-2, no key warnings', () => {
    render(<QueueTodoList todo={todo} />);
    const l = labels();
    expect(l).toHaveLength(2);
    expect(l.filter((x) => x.includes('J') && x.includes('X1C-2'))).toHaveLength(1);
    expect(l.filter((x) => x.includes('K') && !x.includes('X1C-2'))).toHaveLength(1);
    expect(keyWarnings()).toEqual([]);
  });
});

describe('model group with a picture of the kept printer only', () => {
  it('K under the picture, J named on X1C-2, once each', () => {
    render(<QueueTodoList todo={modelTodo({ printers: [{ id: 1, name: 'X1C-1' }], ams_pictures: [pic(1, 'X1C-1')], jobs: [J, K] })} />);
    const l = labels();
    expect(l).toHaveLength(2);
    expect(l.filter((x) => x.includes('J'))).toHaveLength(1);
    expect(keyWarnings()).toEqual([]);
  });
});

describe('model group where the free printer is a picture too', () => {
  it('never two buttons for J on X1C-2, whichever picture is shown', () => {
    render(<QueueTodoList todo={modelTodo({ printers: [{ id: 1, name: 'X1C-1' }], ams_pictures: [pic(1, 'X1C-1'), pic(2, 'X1C-2')], jobs: [J, K] })} />);
    expect(labels().filter((x) => x.includes('J'))).toHaveLength(0);
    const sw = screen.getAllByTestId('todo-ams-printer').find((b) => b.textContent?.includes('X1C-2'))!;
    fireEvent.click(sw);
    expect(labels().filter((x) => x.includes('J'))).toHaveLength(1);
    expect(keyWarnings()).toEqual([]);
  });
});

describe('two folded jobs offered on the same free printer', () => {
  it('one button per job on X1C-2, both named, no key warnings', () => {
    render(<QueueTodoList todo={modelTodo({ printers: [{ id: 1, name: 'X1C-1' }], ams_pictures: [], jobs: [J, J2, K] })} />);
    const l = labels();
    expect(l).toHaveLength(3);
    expect(l.filter((x) => x.includes('X1C-2'))).toHaveLength(2);
    expect(new Set(l).size).toBe(3);
    expect(keyWarnings()).toEqual([]);
    const heading = within(screen.getByTestId('queue-todo-list')).getByRole('heading');
    expect(heading.textContent).not.toContain('X1C-1');
  });
});

describe('regression: a single job on its own printer keeps the plain label', () => {
  it('reads just "Print anyway"', () => {
    const todo = {
      count: 1,
      groups: [{ printer_id: 1, printer_name: 'X1C-1', target_model: null, printer_model: 'X1C', prepare: [], entries: [{ ...entryBase, printers: [], ams_picture: null, jobs: [{ ...K, short_only: true, short_only_printer_ids: [1] }] }] }],
    } as unknown as QueueTodo;
    render(<QueueTodoList todo={todo} />);
    expect(labels()).toHaveLength(1);
    expect(labels()[0]).not.toContain(':');
  });
});
void spy;
