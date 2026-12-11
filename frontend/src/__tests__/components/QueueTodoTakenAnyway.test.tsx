/** A printer taken by a job just sent with Print anyway. */
import { describe, it, expect, vi } from 'vitest';
import { screen } from '@testing-library/react';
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

const fil = [{ type: 'PLA', color: '#7B5545', color_name: 'Earth Brown', no_stock: false, short: true }];

describe('CA taken printer', () => {
  it('pinned job on a taken printer: entry shown, no Print anyway', () => {
    const todo = {
      count: 1,
      groups: [{ printer_id: 3, printer_name: 'P1', target_model: null, entries: [{
        kind: 'load_filament', detail: null, printers: [], filaments: fil,
        jobs: [{ id: 14, name: 'Second', can_start: false, short_only: false, short_only_printer_ids: [] }],
      }] }],
    } as unknown as QueueTodo;
    render(<QueueTodoList todo={todo} />);
    expect(screen.getByTestId('todo-entry-load_filament')).toBeInTheDocument();
    expect(screen.queryByTestId('todo-print-anyway')).toBeNull();
  });
  it('model job short on taken P and free Q: one button, for Q only', () => {
    const todo = {
      count: 1,
      groups: [{ printer_id: null, printer_name: 'P1S', target_model: 'P1S', entries: [{
        kind: 'load_filament', detail: null, filaments: fil,
        printers: [{ id: 3, name: 'P1' }, { id: 4, name: 'Q1' }],
        jobs: [{ id: 15, name: 'Model', can_start: true, short_only: true, short_only_printer_ids: [4] }],
      }] }],
    } as unknown as QueueTodo;
    render(<QueueTodoList todo={todo} />);
    const buttons = screen.getAllByTestId('todo-print-anyway');
    expect(buttons).toHaveLength(1);
    expect(buttons[0]).toHaveTextContent('Q1');
  });
});
