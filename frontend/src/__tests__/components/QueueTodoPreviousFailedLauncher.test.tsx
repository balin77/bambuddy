/**
 * The Resume question of a "Last print failed" entry in the To do launcher:
 * Escape closes only the question, and a refetch keeps it open.
 */
import { describe, it, expect, vi } from 'vitest';
import { screen, fireEvent, waitFor, render as rtlRender } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { http, HttpResponse } from 'msw';
import { ToastProvider } from '../../contexts/ToastContext';
import { server } from '../mocks/server';
import type { QueueTodo, QueueTodoEntry } from '../../api/client';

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
      hideUnpermitted: false,
      hasAnyPermission: () => true,
      canModify: () => true,
    }),
  };
});

import { QUEUE_TODO_KEY } from '../../hooks/useQueueTodo';
import { QueueTodoLauncher } from '../../components/QueueTodoLauncher';

const entry = (over: Partial<QueueTodoEntry>): QueueTodoEntry => ({
  kind: 'plate_clear', jobs: [{ id: 14, name: 'Lamp', can_start: true }], filaments: [], printers: [], detail: null,
  priority: null, priority_hours: null, plate_capacity: null, ...over,
});

let current: QueueTodo;
let client: QueryClient;
function serve(entries: QueueTodoEntry[]) {
  current = { count: entries.length, groups: [{ printer_id: 7, printer_name: 'Shelf X1C', target_model: null, prepare: [], entries }] };
  server.use(
    http.get('/api/v1/queue/todo', () => HttpResponse.json(current)),
    http.get('/api/v1/printers/7/status', () => HttpResponse.json({ state: 'PAUSE' })),
    http.post('/api/v1/queue/printer/7/resume', () => {
      current = { count: 0, groups: [] };
      return HttpResponse.json({ acknowledged: 1, restored: 0 });
    }),
    http.post('/api/v1/printers/7/clear-plate', () => {
      current = { count: 0, groups: [] };
      return HttpResponse.json({ success: true, message: 'ok' });
    }),
  );
}

async function openPanel() {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  rtlRender(
    <QueryClientProvider client={client}>
      <MemoryRouter><ToastProvider><QueueTodoLauncher /></ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  );
  fireEvent.click(await screen.findByRole('button', { name: /To do: / }));
}
const panel = () => screen.queryByRole('dialog', { name: 'To do' });

describe('Launcher and the Resume question of previous_failed', () => {
  it('Escape closes the Resume question, not the panel', async () => {
    serve([entry({ kind: 'previous_failed' })]);
    await openPanel();
    fireEvent.click(await screen.findByRole('button', { name: 'Resume after failure' }));
    await screen.findByText(/Shelf X1C/, { selector: 'p' });
    fireEvent.keyDown(document, { key: 'Escape' });
    fireEvent.keyDown(window, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByText(/Shelf X1C/, { selector: 'p' })).not.toBeInTheDocument());
    expect(panel()).toBeInTheDocument();
  });

  it('a refetch that empties the list keeps the open question; confirming resumes and toasts', async () => {
    serve([entry({ kind: 'previous_failed' })]);
    await openPanel();
    fireEvent.click(await screen.findByRole('button', { name: 'Resume after failure' }));
    await screen.findByText(/Shelf X1C/, { selector: 'p' });
    current = { count: 0, groups: [] };
    await client.invalidateQueries({ queryKey: QUEUE_TODO_KEY });
    await new Promise((r) => setTimeout(r, 50));
    expect(screen.getByText(/Shelf X1C/, { selector: 'p' })).toBeInTheDocument();
    expect(panel()).toBeInTheDocument();
    current = { count: 1, groups: current.groups };
    serve([entry({ kind: 'previous_failed' })]);
    const buttons = screen.getAllByRole('button', { name: 'Resume after failure' });
    fireEvent.click(buttons[buttons.length - 1]);
    expect(await screen.findByText(/Gate cleared on 1/)).toBeInTheDocument();
  });
});
