/**
 * A refused To do action reads the list again.
 *
 * Start does (useStartQueueItem). "Plate is clear" and "Switch on again" do
 * too: a 400 because the plate was already cleared elsewhere, or a plug that is
 * gone, would otherwise leave the stale entry with its button until some other
 * refetch comes along.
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

const todo = (kind: 'plate_clear' | 'power_on_failed'): QueueTodo => ({
  count: 1,
  groups: [
    {
      printer_id: 1,
      printer_name: 'Alpha',
      target_model: null,
      entries: [{ kind, jobs: [{ id: 10, name: 'Benchy', can_start: false }], filaments: [], printers: [], detail: null }],
    },
  ],
});

const todoInvalidated = (spy: ReturnType<typeof vi.spyOn>) =>
  spy.mock.calls.some(([filters]) => JSON.stringify((filters as { queryKey?: unknown })?.queryKey) === '["queue-todo"]');

let spy: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  perms.granted = new Set(['printers:clear_plate', 'smart_plugs:read', 'smart_plugs:control', 'queue:read_all']);
  spy = vi.spyOn(QueryClient.prototype, 'invalidateQueries');
});
afterEach(() => spy.mockRestore());

describe('refused To do actions refresh the list', () => {
  it('Plate is clear refused (already cleared elsewhere)', async () => {
    const failed = vi.fn();
    server.use(
      http.post('/api/v1/printers/1/clear-plate', () => {
        failed();
        return HttpResponse.json({ detail: 'Printer is not awaiting plate-clear acknowledgment (state=IDLE)' }, { status: 400 });
      }),
    );
    render(<QueueTodoList todo={todo('plate_clear')} />);
    fireEvent.click(screen.getByRole('button', { name: 'Plate is clear' }));
    await waitFor(() => expect(failed).toHaveBeenCalled());
    await waitFor(() => expect(screen.getByText(/not awaiting plate-clear/)).toBeInTheDocument());
    expect(todoInvalidated(spy)).toBe(true);
  });

  it('Switch on again refused (no plug any more)', async () => {
    server.use(
      http.get('/api/v1/bulk/card-plugs', () => HttpResponse.json({ 1: { plug: null, scripts: [] } })),
      http.get('/api/v1/smart-plugs/by-printer/1', () => HttpResponse.json(null)),
    );
    render(<QueueTodoList todo={todo('power_on_failed')} />);
    const button = await screen.findByRole('button', { name: /switch on again/i });
    fireEvent.click(button);
    await waitFor(() => expect(screen.getByText('No smart plug found for this printer')).toBeInTheDocument());
    expect(todoInvalidated(spy)).toBe(true);
  });
});
