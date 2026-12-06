/**
 * Escape inside the To do panel closes what is up in an entry (a question,
 * the scanner), not the panel under it.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, fireEvent, waitFor, within, render as rtlRender } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { http, HttpResponse } from 'msw';
import { ToastProvider } from '../../contexts/ToastContext';
import { server } from '../mocks/server';
import type { QueueTodo, QueueTodoEntry, QueueTodoPicture, QueueTodoPictureSlot } from '../../api/client';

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

const incoming = { filament_index: 0, type: 'PLA', color: '#C8102E', color_name: 'Lava Red', required_g: 50, stock_count: 1 };
function slot(trayId: number, more: Partial<QueueTodoPictureSlot> = {}): QueueTodoPictureSlot {
  return {
    ams_id: 0, tray_id: trayId, is_ht: false, is_external: false, ams_type: 1, type: 'PLA', color: '#000000',
    extra_colors: '', effect_type: '', subtype: '', color_name: '', tray_sub_brands: '', tray_info_idx: '',
    remaining_g: null, remain_percent: null, rfid: false, state: 'keep', incoming: null, ...more,
  };
}
const picture: QueueTodoPicture = {
  printer_id: 7, printer_name: 'Shelf X1C', compact: false, unplaced: [],
  units: [{ ams_id: 0, ams_type: 1, kind: 'ams', nozzle: null, collapsed: false, slots: [slot(0), slot(1), slot(2, { state: 'out', incoming }), slot(3)] }],
};

const entry = (over: Partial<QueueTodoEntry>): QueueTodoEntry => ({
  kind: 'load_filament', jobs: [{ id: 14, name: 'Lamp', can_start: true }], filaments: [], printers: [], detail: null,
  priority: null, priority_hours: null, plate_capacity: null, ...over,
});

function serve(entries: QueueTodoEntry[]) {
  const todo: QueueTodo = { count: entries.length, groups: [{ printer_id: 7, printer_name: 'Shelf X1C', target_model: null, prepare: [], entries }] };
  server.use(
    http.get('/api/v1/queue/todo', () => HttpResponse.json(todo)),
    http.get('/api/v1/inventory/spools', () => HttpResponse.json([])),
    http.get('/api/v1/inventory/assignments', () => HttpResponse.json([])),
    http.get('/api/v1/settings/', () => HttpResponse.json({})),
    http.get('/api/v1/spoolman/status', () => HttpResponse.json({ enabled: false, connected: false, url: '' })),
    http.post('/api/v1/queue/14/start', () =>
      HttpResponse.json(
        { detail: { code: 'insufficient_filament', message: 'short', deficit: [{ slot_id: 1, required_grams: 40, remaining_grams: 12 }] } },
        { status: 409 },
      ),
    ),
  );
}

let client: QueryClient;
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

async function escapeKeepsPanel(questionGone: () => boolean) {
  fireEvent.keyDown(document, { key: 'Escape' });
  await waitFor(() => expect(questionGone()).toBe(true));
  expect(panel()).toBeInTheDocument();
  // With nothing up in an entry, Escape closes the panel.
  fireEvent.keyDown(document, { key: 'Escape' });
  await waitFor(() => expect(panel()).toBeNull());
}

beforeEach(() => vi.unstubAllGlobals());

describe('Escape in the To do panel', () => {
  it('closes the refill question and leaves the panel open', async () => {
    serve([entry({ kind: 'plate_changer_empty', plate_capacity: 12 })]);
    await openPanel();
    fireEvent.click(await screen.findByRole('button', { name: 'Refilled / Emptied' }));
    expect(screen.getByText(/The count goes back to 12/)).toBeInTheDocument();
    await escapeKeepsPanel(() => screen.queryByText(/The count goes back to 12/) === null);
  });

  it('closes the start question and leaves the panel open', async () => {
    serve([entry({ kind: 'start_staged' })]);
    await openPanel();
    fireEvent.click(await screen.findByRole('button', { name: /Start Print/ }));
    expect(await screen.findByText('Insufficient filament')).toBeInTheDocument();
    await escapeKeepsPanel(() => screen.queryByText('Insufficient filament') === null);
  });

  it('ends a scan in the slot picker and leaves the panel open', async () => {
    serve([entry({ ams_picture: picture })]);
    await openPanel();
    fireEvent.click(await screen.findByRole('button', { name: /^A3 - / }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Assign Spool' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Scan a spool QR' }));
    await screen.findByRole('button', { name: /take photo/i });
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(await screen.findByRole('button', { name: 'Scan a spool QR' })).toBeInTheDocument();
    expect(panel()).toBeInTheDocument();
  });

  it('closes a slot menu opened over the picker and leaves the picker open', async () => {
    serve([entry({ ams_picture: picture })]);
    await openPanel();
    fireEvent.click(await screen.findByRole('button', { name: /^A3 - / }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Assign Spool' }));
    expect(await screen.findByTestId('todo-assign-picker')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /^A1 - / }));
    expect(await screen.findByRole('menuitem', { name: 'Assign Spool' })).toBeInTheDocument();
    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('menuitem', { name: 'Assign Spool' })).toBeNull());
    expect(screen.getByTestId('todo-assign-picker')).toBeInTheDocument();
    expect(panel()).toBeInTheDocument();
    // With nothing over it, Escape closes the picker.
    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByTestId('todo-assign-picker')).toBeNull());
    expect(panel()).toBeInTheDocument();
  });
});

describe('two spool pickers open', () => {
  it('closes only the one in use on Escape', async () => {
    const todo: QueueTodo = {
      count: 2,
      groups: [7, 8].map((id) => ({
        printer_id: id, printer_name: `P${id}`, target_model: null, prepare: [],
        entries: [entry({ jobs: [{ id: id * 10, name: `Lamp ${id}`, can_start: true }], ams_picture: { ...picture, printer_id: id, printer_name: `P${id}` } })],
      })),
    };
    serve([]);
    server.use(http.get('/api/v1/queue/todo', () => HttpResponse.json(todo)));
    await openPanel();
    for (const index of [0, 1]) {
      fireEvent.click((await screen.findAllByRole('button', { name: /^A3 - / }))[index]);
      fireEvent.click(await screen.findByRole('menuitem', { name: 'Assign Spool' }));
      await waitFor(() => expect(screen.getAllByTestId('todo-assign-picker')).toHaveLength(index + 1));
    }
    const second = screen.getAllByTestId('todo-assign-picker')[1];
    within(second).getByRole('textbox').focus();
    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.getAllByTestId('todo-assign-picker')).toHaveLength(1));
    expect(panel()).toBeInTheDocument();
  });
});

describe('the To do panel emptied under an open dialog', () => {
  it('stays, with the dialog, until the dialog closes', async () => {
    serve([entry({ kind: 'plate_changer_empty', plate_capacity: 12 })]);
    await openPanel();
    fireEvent.click(await screen.findByRole('button', { name: 'Refilled / Emptied' }));
    expect(screen.getByText(/The count goes back to 12/)).toBeInTheDocument();
    // Elsewhere the changer was refilled: the next list is empty.
    server.use(http.get('/api/v1/queue/todo', () => HttpResponse.json({ count: 0, groups: [] })));
    await client.invalidateQueries({ queryKey: ['queue-todo'] });
    await waitFor(() => expect(client.getQueryData<QueueTodo>(['queue-todo'])?.count).toBe(0));
    expect(panel()).toBeInTheDocument();
    expect(screen.getByText(/The count goes back to 12/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(panel()).toBeNull());
    expect(screen.queryByRole('button', { name: /To do: / })).toBeNull();
  });
});

describe('the To do sheet on a phone', () => {
  it('locks the page behind it, keeps its scrolling inside and clears the home indicator', async () => {
    serve([entry({ kind: 'plate_changer_empty', plate_capacity: 12 })]);
    await openPanel();
    expect(document.body.style.overflow).toBe('hidden');
    const dialog = panel()!;
    expect(dialog.className).toContain('max-h-[85dvh]');
    expect(dialog.className).not.toMatch(/max-h-\[\d+vh\]/);
    const scroll = screen.getByTestId('queue-todo-scroll');
    expect(scroll.className).toContain('overscroll-contain');
    expect(scroll.className).toContain('env(safe-area-inset-bottom)');
    fireEvent.click(screen.getByRole('button', { name: 'Close' }));
    await waitFor(() => expect(panel()).toBeNull());
    expect(document.body.style.overflow).toBe('');
  });
});
