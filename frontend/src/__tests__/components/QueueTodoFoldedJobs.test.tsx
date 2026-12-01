/**
 * The held jobs a printer takes together are one load entry (#3726): each job
 * is listed with what it misses, and the jobs that do not fit wait behind the
 * entry in one quiet line.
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

const fil = (color: string, color_name: string): QueueTodoFilament => ({
  type: 'PLA', color, color_name, no_stock: false, short: false, short_trays: [], required_grams: null,
});
const orange = fil('#FF8C00', 'Orange');
const yellow = fil('#F4EE2A', 'Yellow');
const pink = fil('#E8AFCF', 'Sakura Pink');
const green = fil('#39541A', 'Forest Green');

function todo(more: { count: number; filaments: QueueTodoFilament[] } | null): QueueTodo {
  return {
    count: 1,
    groups: [{
      printer_id: null,
      printer_name: 'A1 Mini',
      target_model: 'A1 Mini',
      entries: [{
        kind: 'load_filament',
        jobs: [
          { id: 122, name: 'Plate 2', can_start: false, filaments: [orange] },
          { id: 123, name: 'Plate 3', can_start: false, filaments: [yellow] },
        ],
        filaments: [orange, yellow],
        printers: [{ id: 7, name: 'MiniBobby' }],
        detail: null,
        priority: 'priority_in',
        priority_hours: 72,
        plate_capacity: null,
        ams_pictures: [],
        more,
      }],
      prepare: [],
    }],
  };
}

describe('QueueTodoList folded load entry', () => {
  it('lists each job with what it misses and the jobs waiting behind it', () => {
    render(<QueueTodoList todo={todo({ count: 5, filaments: [pink, green] })} />);

    const rows = screen.getAllByTestId('todo-entry-job');
    expect(rows).toHaveLength(2);
    expect(within(rows[0]).getByText('Plate 2')).toBeInTheDocument();
    expect(within(rows[0]).getByText('PLA Orange')).toBeInTheDocument();
    expect(within(rows[1]).getByText('PLA Yellow')).toBeInTheDocument();

    const more = screen.getByTestId('todo-more');
    expect(more).toHaveTextContent('5 more jobs wait for:');
    expect(within(more).getByText('PLA Sakura Pink')).toBeInTheDocument();
    expect(within(more).getByText('PLA Forest Green')).toBeInTheDocument();
    expect(within(more).getAllByRole('img').map((dot) => dot.getAttribute('aria-label'))).toEqual(['Sakura Pink', 'Forest Green']);
    // The waiting jobs are no entries of their own.
    expect(screen.getAllByTestId('todo-entry-load_filament')).toHaveLength(1);
  });

  it('shows no line when no job waits behind the entry', () => {
    render(<QueueTodoList todo={todo(null)} />);

    expect(screen.queryByTestId('todo-more')).not.toBeInTheDocument();
    expect(screen.getAllByTestId('todo-entry-job')).toHaveLength(2);
  });
});
