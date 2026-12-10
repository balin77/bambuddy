/**
 * A refused "Resume" of a paused To do entry reads the list again.
 *
 * Plate is clear, Refill, Switch on and Start refresh the list when the server
 * refuses (the state changed under it), and so does Resume: a 400 "Printer not
 * connected" (switched off meanwhile) must not leave the stale "Print paused"
 * entry with its buttons.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { screen, waitFor, fireEvent } from '@testing-library/react';
import { QueryClient } from '@tanstack/react-query';
import { http, HttpResponse } from 'msw';
import { render } from '../utils';
import { server } from '../mocks/server';
import type { QueueTodo } from '../../api/client';

const perms = { granted: new Set<string>() };

vi.mock('../../contexts/AuthContext', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../contexts/AuthContext')>();
  return {
    ...actual,
    useAuth: () => ({
      user: { id: 1, username: 'op', permissions: [] },
      authEnabled: true,
      loading: false,
      isAdmin: false,
      hasPermission: (p: string) => perms.granted.has(p),
      hasAnyPermission: (...ps: string[]) => ps.some((p) => perms.granted.has(p)),
      canModify: () => true,
    }),
  };
});

import { QueueTodoList } from '../../components/QueueTodoList';

const todo: QueueTodo = {
  count: 1,
  groups: [
    {
      printer_id: 3,
      printer_name: 'Shelf X1C',
      target_model: null,
      prepare: [],
      entries: [
        {
          kind: 'print_paused',
          jobs: [],
          filaments: [],
          printers: [],
          detail: null,
          paused: { job_name: 'Benchy', progress: 40, remaining_minutes: 30, cause: 'paused', ran_out: null, expected: null, error: null, more_errors: 0 },
        },
      ],
    },
  ],
} as unknown as QueueTodo;

const todoInvalidated = (spy: ReturnType<typeof vi.spyOn>) =>
  spy.mock.calls.some(([filters]) => JSON.stringify((filters as { queryKey?: unknown })?.queryKey) === '["queue-todo"]');

let spy: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  perms.granted = new Set(['printers:pause_resume', 'printers:stop', 'queue:read_all']);
  spy = vi.spyOn(QueryClient.prototype, 'invalidateQueries');
});
afterEach(() => spy.mockRestore());

describe('refused Resume', () => {
  it('reads the list again', async () => {
    server.use(
      http.post('/api/v1/printers/3/print/resume', () => HttpResponse.json({ detail: 'Printer not connected' }, { status: 400 })),
    );
    render(<QueueTodoList todo={todo} />);
    fireEvent.click(screen.getByRole('button', { name: 'Resume' }));
    await waitFor(() => expect(screen.getByText('Printer not connected')).toBeInTheDocument());
    expect(todoInvalidated(spy)).toBe(true);
  });
});
