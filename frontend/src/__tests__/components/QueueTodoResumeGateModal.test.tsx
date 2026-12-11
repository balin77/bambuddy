/**
 * The Resume question of a "Last print failed" entry inside the launcher.
 * Escape should close only the question; a refetch should not drop it.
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

import { QueueTodoLauncher } from '../../components/QueueTodoLauncher';

const entry = (over: Partial<QueueTodoEntry>): QueueTodoEntry => ({
  kind: 'plate_clear', jobs: [{ id: 14, name: 'Lamp', can_start: true }], filaments: [], printers: [], detail: null,
  priority: null, priority_hours: null, plate_capacity: null, ...over,
});

let current: QueueTodo;
function serve(entries: QueueTodoEntry[]) {
  current = { count: entries.length, groups: [{ printer_id: 7, printer_name: 'Shelf X1C', target_model: null, prepare: [], entries }] };
  server.use(
    http.get('/api/v1/queue/todo', () => HttpResponse.json(current)),
    http.get('/api/v1/printers/7/status', () => HttpResponse.json({ state: 'PAUSE' })),
    http.post('/api/v1/printers/7/clear-plate', () => {
      current = { count: 0, groups: [] };
      return HttpResponse.json({ success: true, message: 'ok' });
    }),
  );
}

async function openPanel() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  rtlRender(
    <QueryClientProvider client={client}>
      <MemoryRouter><ToastProvider><QueueTodoLauncher /></ToastProvider></MemoryRouter>
    </QueryClientProvider>,
  );
  fireEvent.click(await screen.findByRole('button', { name: /To do: / }));
}
const panel = () => screen.queryByRole('dialog', { name: 'To do' });


describe('Resume question of a Last print failed entry', () => {
  it('Escape on the resume question closes the question, not the panel', async () => {
    serve([entry({ kind: 'previous_failed' })]);
    await openPanel();
    fireEvent.click(await screen.findByRole('button', { name: 'Resume after failure' }));
    await screen.findByText(/Clear the previous-print gate on Shelf X1C/);
    fireEvent.keyDown(document, { key: 'Escape' });
    fireEvent.keyDown(window, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByText(/Clear the previous-print gate/)).not.toBeInTheDocument());
    expect(panel()).toBeInTheDocument();
  });

  it('marks the entry as holding a dialog while the question is open (list held on refetch)', async () => {
    serve([entry({ kind: 'previous_failed' })]);
    await openPanel();
    fireEvent.click(await screen.findByRole('button', { name: 'Resume after failure' }));
    await screen.findByText(/Clear the previous-print gate on Shelf X1C/);
    expect(document.querySelector('[data-todo-modal-open]')).not.toBeNull();
  });
});
