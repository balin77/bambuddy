/**
 * An "Any <model>" group asking for one printer that has a section of its own
 * (a plate to clear, a paused print, prepare lines) keeps "Any <model>": two
 * sections must not carry that printer's name.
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
      authEnabled: false,
      loading: false,
      isAdmin: true,
      hasPermission: () => true,
      hasAnyPermission: () => true,
      canModify: () => true,
    }),
  };
});

import { QueueTodoList } from '../../components/QueueTodoList';

const todo: QueueTodo = {
  count: 2,
  groups: [
    {
      printer_id: 7,
      printer_name: 'MiniBobby',
      target_model: null,
      entries: [
        {
          kind: 'plate_clear',
          jobs: [{ id: 20, name: 'Model job', can_start: false }],
          filaments: [],
          printers: [],
          detail: null,
          priority: null,
          priority_hours: null,
          plate_capacity: null,
        },
      ],
    },
    {
      printer_id: null,
      printer_name: 'A1 Mini',
      target_model: 'A1 Mini',
      entries: [
        {
          kind: 'load_filament',
          jobs: [{ id: 20, name: 'Model job', can_start: false }],
          filaments: [{ type: 'PLA', color: '#7B5545', color_name: 'Earth Brown', no_stock: false }],
          printers: [{ id: 7, name: 'MiniBobby' }],
          detail: null,
          priority: null,
          priority_hours: null,
          plate_capacity: null,
        },
      ],
    },
  ],
};

describe('sole-printer heading of a model group', () => {
  it('does not give two sections the same heading', () => {
    render(<QueueTodoList todo={todo} />);
    const headings = within(screen.getByTestId('queue-todo-list'))
      .getAllByRole('heading', { level: 3 })
      .map((h) => h.textContent);
    expect(new Set(headings).size).toBe(headings.length);
  });
});
