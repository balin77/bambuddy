/**
 * A printer whose failed last print holds back jobs for any printer of its
 * model has a To do entry of its own, with the Resume of the Queue page:
 * same call, permission and confirmation.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, waitFor, fireEvent, render as rtlRender } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { ToastProvider } from '../../contexts/ToastContext';
import type { QueueTodo, QueueTodoEntry } from '../../api/client';

const perms = { granted: new Set<string>(), hide: false, ownerOk: (_owner: number | null | undefined) => true };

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
      hideUnpermitted: perms.hide,
      hasAnyPermission: (...ps: string[]) => ps.some((p) => perms.granted.has(p)),
      canModify: (_r: string, _a: string, owner: number | null | undefined) =>
        (perms.granted.has('queue:update_all') || perms.granted.has('queue:update_own')) && perms.ownerOk(owner),
    }),
  };
});


import { api } from '../../api/client';
import { QueueTodoList } from '../../components/QueueTodoList';

const entry: QueueTodoEntry = {
  kind: 'previous_failed',
  jobs: [{ id: 5, name: 'Lamp', can_start: false }],
  filaments: [],
  printers: [],
  detail: null,
};
const todo: QueueTodo = {
  count: 1,
  groups: [{ printer_id: 3, printer_name: 'Shelf X1C', target_model: null, prepare: [], entries: [entry] }],
};

let client: QueryClient;
function renderList() {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const invalidate = vi.spyOn(client, 'invalidateQueries');
  rtlRender(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ToastProvider>
          <QueueTodoList todo={todo} overlayZIndex="z-[70]" />
        </ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
  return invalidate;
}

beforeEach(() => {
  vi.restoreAllMocks();
  perms.granted = new Set();
  perms.hide = false;
});

describe('Last print failed', () => {
  it('names the entry and the job it holds back', () => {
    renderList();
    expect(screen.getByTestId('todo-entry-previous_failed')).toBeInTheDocument();
    expect(screen.getByText('Last print failed')).toBeInTheDocument();
    expect(screen.getByText('Lamp')).toBeInTheDocument();
  });

  it('asks first, then clears the gate of that printer and refreshes the queue and the list', async () => {
    perms.granted = new Set(['queue:update_all']);
    const resume = vi.spyOn(api, 'resumeQueueAfterFailure').mockResolvedValue({ acknowledged: 1, restored: 0 } as never);
    const invalidate = renderList();
    fireEvent.click(screen.getByRole('button', { name: 'Resume after failure' }));
    expect(resume).not.toHaveBeenCalled();
    expect(screen.getByText(/Clear the previous-print gate on Shelf X1C/)).toBeInTheDocument();
    const buttons = screen.getAllByRole('button', { name: 'Resume after failure' });
    fireEvent.click(buttons[buttons.length - 1]);
    await waitFor(() => expect(resume).toHaveBeenCalledWith(3));
    expect(await screen.findByText('Gate cleared on 1 failed print(s)')).toBeInTheDocument();
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['queue'] });
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['queue-todo'] });
  });

  it('says so when the resume fails', async () => {
    perms.granted = new Set(['queue:update_all']);
    vi.spyOn(api, 'resumeQueueAfterFailure').mockRejectedValue(new Error('boom'));
    renderList();
    fireEvent.click(screen.getByRole('button', { name: 'Resume after failure' }));
    const buttons = screen.getAllByRole('button', { name: 'Resume after failure' });
    fireEvent.click(buttons[buttons.length - 1]);
    expect(await screen.findByText('Failed to resume queue')).toBeInTheDocument();
  });

  it('is greyed out without queue:update_all, with the reason', () => {
    renderList();
    const button = screen.getByRole('button', { name: 'Resume after failure' });
    expect(button).toBeDisabled();
    expect(button).toHaveAttribute('title', 'You do not have permission to edit queue items');
  });

  it('is absent without queue:update_all when the hide option is on, the entry stays', () => {
    perms.hide = true;
    renderList();
    expect(screen.queryByRole('button', { name: 'Resume after failure' })).toBeNull();
    expect(screen.getByTestId('todo-entry-previous_failed')).toBeInTheDocument();
  });
});

describe('Last print failed: restored jobs', () => {
  it('names the skipped jobs that came back, as the Queue page does', async () => {
    perms.granted = new Set(['queue:update_all']);
    vi.spyOn(api, 'resumeQueueAfterFailure').mockResolvedValue({ acknowledged: 1, restored: 2 } as never);
    renderList();
    fireEvent.click(screen.getByRole('button', { name: 'Resume after failure' }));
    const buttons = screen.getAllByRole('button', { name: 'Resume after failure' });
    fireEvent.click(buttons[buttons.length - 1]);
    expect(await screen.findByText(/2 job\(s\) restored to pending/)).toBeInTheDocument();
  });
});
