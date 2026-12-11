/**
 * A model job folded beside a kept-free printer gets the unbound Print anyway,
 * next to the bound one of the job the printer is kept for. Payload as built by
 * the backend (X1C-1 kept for K; J and K both short on X1C-1 and X1C-2).
 */
import { describe, it, expect, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import { render } from '../utils';
import type { QueueTodo } from '../../api/client';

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

const f = { type: 'PLA', color: '#FF0000', color_name: '', no_stock: false, nozzle: null, short: true, short_trays: [], required_grams: null };
const todo = {
  count: 1,
  groups: [{ printer_id: null, printer_name: 'X1C', target_model: 'X1C', printer_model: 'X1C', prepare: [], entries: [{
    kind: 'load_filament', detail: null, priority: null, priority_hours: null, plate_capacity: null, more: null,
    printers: [{ id: 1, name: 'X1C-1' }], filaments: [f], slot_hints: [], ams_pictures: [],
    jobs: [
      { id: 6, name: 'J', can_start: true, short_only: true, short_only_printer_ids: [], filaments: [f] },
      { id: 7, name: 'K', can_start: true, short_only: true, short_only_printer_ids: [1], filaments: [f] },
    ],
  }] }],
} as unknown as QueueTodo;

describe('Unbound Print anyway beside a bound one', () => {
  it('one button per job, never both for the same job', () => {
    render(<QueueTodoList todo={todo} />);
    expect(screen.getAllByTestId('todo-print-anyway')).toHaveLength(2);
  });
  it('the two buttons can be told apart (job or printer named)', () => {
    render(<QueueTodoList todo={todo} />);
    const labels = screen.getAllByTestId('todo-print-anyway').map((b) => b.getAttribute('aria-label'));
    expect(new Set(labels).size).toBe(2);
  });
  it('the heading does not name only X1C-1 while J is started elsewhere', () => {
    render(<QueueTodoList todo={todo} />);
    const heading = within(screen.getByTestId('queue-todo-list')).getByRole('heading');
    expect(heading.textContent).not.toContain('X1C-1');
  });
});

const bound = {
  ...todo,
  groups: [{
    ...todo.groups[0],
    entries: [{
      ...todo.groups[0].entries[0],
      jobs: [
        { id: 6, name: 'J', can_start: true, short_only: false, short_only_printer_ids: [2], short_only_elsewhere: [{ id: 2, name: 'X1C-2' }], filaments: [f] },
        { id: 7, name: 'K', can_start: true, short_only: true, short_only_printer_ids: [1], filaments: [f] },
      ],
    }],
  }],
} as unknown as QueueTodo;

describe('Print anyway on a free printer the entry does not show', () => {
  it('offers the folded job on that printer, by name, beside the kept one', () => {
    render(<QueueTodoList todo={bound} />);
    const labels = screen.getAllByTestId('todo-print-anyway').map((b) => b.getAttribute('aria-label'));
    expect(labels).toHaveLength(2);
    expect(labels.some((l) => l?.includes('J') && l.includes('X1C-2'))).toBe(true);
    expect(labels.some((l) => l?.includes('K') && !l.includes('X1C-2'))).toBe(true);
  });
  it('keeps the "Any" heading', () => {
    render(<QueueTodoList todo={bound} />);
    const heading = within(screen.getByTestId('queue-todo-list')).getByRole('heading');
    expect(heading.textContent).not.toContain('X1C-1');
  });
});
