/**
 * The To do list over time. A refetch while the user acts,
 * a question whose job is gone, double clicks and refused starts.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, fireEvent, within, waitFor, render as rtlRender, act } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { http, HttpResponse } from 'msw';
import type { ReactNode } from 'react';
import { ToastProvider } from '../../contexts/ToastContext';
import { server } from '../mocks/server';
import type { QueueTodo, QueueTodoEntry, QueueTodoFilament, QueueTodoPicture, QueueTodoPictureSlot } from '../../api/client';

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

import { QueueTodoList } from '../../components/QueueTodoList';

const lavaRed: QueueTodoFilament = { type: 'PLA', color: '#C8102E', color_name: 'Lava Red', no_stock: false };
const incoming = { filament_index: 0, type: 'PLA', color: '#C8102E', color_name: 'Lava Red', required_g: 50, stock_count: 1 };

function slot(trayId: number, more: Partial<QueueTodoPictureSlot> = {}): QueueTodoPictureSlot {
  return {
    ams_id: 0, tray_id: trayId, is_ht: false, is_external: false, ams_type: 1, type: 'PLA', color: '#000000',
    extra_colors: '', effect_type: '', subtype: '', color_name: '', tray_sub_brands: '', tray_info_idx: '',
    remaining_g: null, remain_percent: null, rfid: false, state: 'keep', incoming: null, ...more,
  };
}

function pictureOf(printerId: number, name: string): QueueTodoPicture {
  return {
    printer_id: printerId, printer_name: name, compact: false, unplaced: [], filaments: [lavaRed],
    units: [{
      ams_id: 0, ams_type: 1, kind: 'ams', nozzle: null, collapsed: false,
      slots: [slot(0), slot(1), slot(2, { state: 'out', incoming }), slot(3)],
    }],
  };
}

type Job = QueueTodoEntry['jobs'][number];
const job = (id: number, name: string, more: Partial<Job> = {}): Job =>
  ({ id, name, can_start: false, short_only: false, short_only_printer_ids: [], ...more });

function entry(kind: QueueTodoEntry['kind'], jobs: Job[], more: Partial<QueueTodoEntry> = {}): QueueTodoEntry {
  return {
    kind, jobs, filaments: kind === 'load_filament' ? [lavaRed] : [], printers: [], detail: null,
    priority: null, priority_hours: null, plate_capacity: null, ...more,
  };
}

const modelTodo = (jobs: Job[]): QueueTodo => ({
  count: 1,
  groups: [{
    printer_id: null, printer_name: 'A1', target_model: 'A1', prepare: [],
    entries: [entry('load_filament', jobs, { printers: [{ id: 1, name: 'A1 Links' }], ams_pictures: [pictureOf(1, 'A1 Links'), pictureOf(2, 'A1 rechts')] })],
  }],
});

const printerTodo = (entries: QueueTodoEntry[]): QueueTodo => ({
  count: entries.length,
  groups: [{ printer_id: 7, printer_name: 'P1S right', target_model: null, entries, prepare: [] }],
});

let client: QueryClient;
// The question's own button (not the entry's, which carries a test id).
const confirmButton = () =>
  screen.getAllByRole('button', { name: 'Print Anyway' }).find((b) => b.getAttribute('data-testid') !== 'todo-print-anyway') as HTMLElement;
function renderList(todo: QueueTodo) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const wrap = (node: ReactNode) => (
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ToastProvider>{node}</ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>
  );
  const view = rtlRender(wrap(<QueueTodoList todo={todo} />));
  return { rerender: (next: QueueTodo) => view.rerender(wrap(<QueueTodoList todo={next} />)) };
}

async function openPicker() {
  fireEvent.click(await screen.findByRole('button', { name: /^A3 - / }));
  fireEvent.click(await screen.findByRole('menuitem', { name: 'Assign Spool' }));
  const picker = await screen.findByTestId('todo-assign-picker');
  fireEvent.change(within(picker).getByRole('textbox'), { target: { value: 'lava' } });
}

beforeEach(() => {
  server.use(
    http.get('/api/v1/inventory/spools', () => HttpResponse.json([])),
    http.get('/api/v1/inventory/assignments', () => HttpResponse.json([])),
    http.get('/api/v1/settings/', () => HttpResponse.json({})),
    http.get('/api/v1/spoolman/status', () => HttpResponse.json({ enabled: false, connected: false, url: '' })),
    http.get('/api/v1/queue/', () => HttpResponse.json([])),
  );
});

describe('An "Any <model>" entry whose jobs change under an open picker', () => {

  it('keeps the picker when the jobs stay the same', async () => {
    const { rerender } = renderList(modelTodo([job(5, 'Bracket'), job(7, 'Hook')]));
    await openPicker();
    rerender(modelTodo([job(5, 'Bracket'), job(7, 'Hook')]));
    expect(within(screen.getByTestId('todo-assign-picker')).getByRole('textbox')).toHaveValue('lava');
  });

  it('keeps the picker when a later job joins', async () => {
    const { rerender } = renderList(modelTodo([job(5, 'Bracket')]));
    await openPicker();
    rerender(modelTodo([job(5, 'Bracket'), job(9, 'Hook')]));
    expect(within(screen.getByTestId('todo-assign-picker')).getByRole('textbox')).toHaveValue('lava');
  });

});

describe('Starts over time', () => {
  const shortJob = job(14, 'Lamp', { can_start: true, short_only: false, short_only_printer_ids: [7] });

  it('a question whose job started meanwhile: list held, the answer refused, toast and the question closes, list refreshed', async () => {
    const calls: string[] = [];
    server.use(
      http.post('/api/v1/queue/14/start', ({ request }) => {
        const url = new URL(request.url);
        calls.push(url.search);
        if (url.searchParams.get('skip_filament_check')) {
          return HttpResponse.json({ detail: "Can only start pending items, current status: 'printing'" }, { status: 400 });
        }
        return HttpResponse.json(
          { detail: { code: 'insufficient_filament', message: 'short', deficit: [{ slot_id: 1, required_grams: 40, remaining_grams: 12 }] } },
          { status: 409 },
        );
      }),
    );
    const { rerender } = renderList(printerTodo([entry('load_filament', [shortJob], { filaments: [{ ...lavaRed, short: true }] })]));
    const spy = vi.spyOn(client, 'invalidateQueries');
    fireEvent.click(screen.getByTestId('todo-print-anyway'));
    expect(await screen.findByText('Insufficient filament')).toBeInTheDocument();
    // The scheduler started the job elsewhere: the list empties, but is held under the question.
    rerender(printerTodo([]));
    expect(screen.getByTestId('todo-entry-load_filament')).toBeInTheDocument();
    spy.mockClear();
    fireEvent.click(confirmButton());
    await waitFor(() => expect(screen.queryByText('Insufficient filament')).not.toBeInTheDocument());
    expect(await screen.findByText(/Can only start pending items/)).toBeInTheDocument();
    expect(spy).toHaveBeenCalledWith({ queryKey: ['queue-todo'] });
    expect(calls).toHaveLength(2);
    // The held list now follows the latest (empty) one.
    await waitFor(() => expect(screen.queryByTestId('todo-entry-load_filament')).not.toBeInTheDocument());
  });

  it('a double click on Print anyway sends one start', async () => {
    let n = 0;
    server.use(
      http.post('/api/v1/queue/14/start', async () => {
        n += 1;
        await new Promise((r) => setTimeout(r, 30));
        return HttpResponse.json(
          { detail: { code: 'insufficient_filament', message: 'short', deficit: [{ slot_id: 1, required_grams: 40, remaining_grams: 12 }] } },
          { status: 409 },
        );
      }),
    );
    renderList(printerTodo([entry('load_filament', [shortJob], { filaments: [{ ...lavaRed, short: true }] })]));
    const button = screen.getByTestId('todo-print-anyway');
    fireEvent.click(button);
    await act(async () => { await new Promise((r) => setTimeout(r, 5)); });
    fireEvent.click(button);
    expect(await screen.findByText('Insufficient filament')).toBeInTheDocument();
    expect(n).toBe(1);
  });

  it('a double click on the question\'s Print Anyway sends one answer', async () => {
    const skips: string[] = [];
    server.use(
      http.post('/api/v1/queue/14/start', async ({ request }) => {
        const url = new URL(request.url);
        if (url.searchParams.get('skip_filament_check')) {
          skips.push(url.search);
          await new Promise((r) => setTimeout(r, 30));
          return HttpResponse.json({ id: 14 });
        }
        return HttpResponse.json(
          { detail: { code: 'insufficient_filament', message: 'short', deficit: [{ slot_id: 1, required_grams: 40, remaining_grams: 12 }] } },
          { status: 409 },
        );
      }),
    );
    renderList(printerTodo([entry('load_filament', [shortJob], { filaments: [{ ...lavaRed, short: true }] })]));
    fireEvent.click(screen.getByTestId('todo-print-anyway'));
    await screen.findByText('Insufficient filament');
    const confirm = confirmButton();
    fireEvent.click(confirm);
    // A human double click: the second click comes a few ms later, in another task.
    await act(async () => { await new Promise((r) => setTimeout(r, 5)); });
    fireEvent.click(confirm);
    expect(await screen.findByText('Print released to queue')).toBeInTheDocument();
    expect(skips).toHaveLength(1);
  });

  it('a Start refused as busy (409, plain text) says why and keeps no question', async () => {
    server.use(
      http.post('/api/v1/queue/14/start', () =>
        HttpResponse.json({ detail: 'This printer is busy now — start the job once it is free' }, { status: 409 })),
    );
    renderList(printerTodo([entry('start_staged', [job(14, 'Lamp', { can_start: true })])]));
    fireEvent.click(screen.getByRole('button', { name: /Start Print/ }));
    expect(await screen.findByText(/This printer is busy now/)).toBeInTheDocument();
    expect(screen.queryByText('Insufficient filament')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Start Print/ })).toBeEnabled();
  });
});
