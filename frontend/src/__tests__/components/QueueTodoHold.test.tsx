/**
 * What is open in a To do entry (a question, a dialog, the spool picker) is
 * kept when a refetch removes or changes the entry that owns it, in the panel
 * and in the Queue page's list, and a dialog that cannot open leaves nothing
 * set to open later.
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { screen, fireEvent, waitFor, within, render as rtlRender } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { http, HttpResponse } from 'msw';
import type { ReactNode } from 'react';
import { ToastProvider } from '../../contexts/ToastContext';
import { server } from '../mocks/server';
import type { QueueTodo, QueueTodoEntry, QueueTodoPicture, QueueTodoPictureSlot } from '../../api/client';

const perms = { hide: false, granted: null as Set<string> | null };

vi.mock('../../contexts/AuthContext', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../contexts/AuthContext')>();
  return {
    ...actual,
    useAuth: () => ({
      user: { id: 1, username: 'op', permissions: [] },
      authEnabled: true,
      loading: false,
      isAdmin: false,
      hasPermission: (p: string) => perms.granted === null || perms.granted.has(p),
      hideUnpermitted: perms.hide,
      hasAnyPermission: (...ps: string[]) => ps.some((p) => perms.granted === null || perms.granted.has(p)),
      canModify: () => true,
    }),
  };
});

const configureProps = vi.fn();
vi.mock('../../components/ConfigureAmsSlotModal', () => ({
  ConfigureAmsSlotModal: (props: Record<string, unknown>) => {
    configureProps(props);
    return <div data-testid="configure-modal" />;
  },
}));

import { QueueTodoList } from '../../components/QueueTodoList';
import { QueueTodoLauncher } from '../../components/QueueTodoLauncher';

const incoming = { filament_index: 0, type: 'PLA', color: '#C8102E', color_name: 'Lava Red', required_g: 50, stock_count: 1 };
function slot(trayId: number, more: Partial<QueueTodoPictureSlot> = {}): QueueTodoPictureSlot {
  return {
    ams_id: 0, tray_id: trayId, is_ht: false, is_external: false, ams_type: 1, type: 'PLA', color: '#000000',
    extra_colors: '', effect_type: '', subtype: '', color_name: '', tray_sub_brands: '', tray_info_idx: '',
    remaining_g: null, remain_percent: null, rfid: false, state: 'keep', incoming: null, ...more,
  };
}
const pictureOf = (printerId: number): QueueTodoPicture => ({
  printer_id: printerId, printer_name: 'Shelf X1C', compact: false, unplaced: [],
  units: [{ ams_id: 0, ams_type: 1, kind: 'ams', nozzle: null, collapsed: false, slots: [slot(0), slot(1), slot(2, { state: 'out', incoming }), slot(3)] }],
});

const entry = (over: Partial<QueueTodoEntry>): QueueTodoEntry => ({
  kind: 'load_filament', jobs: [{ id: 14, name: 'Lamp', can_start: true }], filaments: [], printers: [], detail: null,
  priority: null, priority_hours: null, plate_capacity: null, ...over,
});
const printerTodo = (entries: QueueTodoEntry[]): QueueTodo => ({
  count: entries.length,
  groups: entries.length === 0 ? [] : [{ printer_id: 7, printer_name: 'Shelf X1C', target_model: null, prepare: [], entries }],
});
const anyModelTodo = (firstJob: number, entries: QueueTodoEntry[] = []): QueueTodo => ({
  count: 1 + entries.length,
  groups: [{
    printer_id: null, printer_name: 'X1C', target_model: 'X1C', prepare: [],
    entries: [
      ...entries,
      entry({
        jobs: [{ id: firstJob, name: 'Lamp', can_start: true }, { id: 90, name: 'Vase', can_start: true }],
        printers: [{ id: 7, name: 'Shelf X1C' }], ams_pictures: [pictureOf(7)],
      }),
    ],
  }],
});

let client: QueryClient;
const wrap = (node: ReactNode) => (
  <QueryClientProvider client={client}>
    <MemoryRouter><ToastProvider>{node}</ToastProvider></MemoryRouter>
  </QueryClientProvider>
);
function renderList(todo: QueueTodo, empty?: ReactNode) {
  client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const view = rtlRender(wrap(<QueueTodoList todo={todo} empty={empty} />));
  return { rerender: (next: QueueTodo) => view.rerender(wrap(<QueueTodoList todo={next} empty={empty} />)) };
}

const spool = {
  id: 214, material: 'PLA', subtype: 'PolyTerra', brand: 'Polymaker', color_name: 'Lava Red', rgba: 'C8102EFF',
  label_weight: 1000, weight_used: 0, storage_location: 'Shelf B2', archived_at: null, slicer_filament_name: 'PLA',
};

beforeEach(() => {
  vi.clearAllMocks();
  perms.hide = false;
  perms.granted = null;
  server.use(
    http.get('/api/v1/inventory/spools', () => HttpResponse.json([spool])),
    http.get('/api/v1/inventory/assignments', () => HttpResponse.json([])),
    http.get('/api/v1/settings/', () => HttpResponse.json({})),
    http.get('/api/v1/spoolman/status', () => HttpResponse.json({ enabled: false, connected: false, url: '' })),
    http.get('/api/v1/queue/', () => HttpResponse.json([])),
    http.post('/api/v1/inventory/assignments', async ({ request }) => HttpResponse.json({ id: 1, ...(await request.json() as object) })),
    http.post('/api/v1/printers/7/refresh-status', () => HttpResponse.json({})),
  );
});

afterEach(() => {
  document.querySelectorAll('[data-stray-marker]').forEach((el) => el.remove());
});

const refillText = /The count goes back to 12/;
const refill = (more: Partial<QueueTodoEntry> = {}) => entry({ kind: 'plate_changer_empty', plate_capacity: 12, ...more });
const powerOff = entry({ kind: 'power_on_failed' });

describe('a refetch that removes or changes the entry that owns what is open', () => {
  it('keeps the refill question and its entry until the question is closed, then shows the latest', async () => {
    const { rerender } = renderList(printerTodo([refill(), powerOff]));
    fireEvent.click(screen.getByRole('button', { name: 'Refilled / Emptied' }));
    expect(screen.getByText(refillText)).toBeInTheDocument();
    rerender(printerTodo([powerOff]));
    expect(screen.getByText(refillText)).toBeInTheDocument();
    expect(screen.getByTestId('todo-entry-plate_changer_empty')).toBeInTheDocument();
    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByText(refillText)).toBeNull());
    expect(screen.queryByTestId('todo-entry-plate_changer_empty')).toBeNull();
    expect(screen.getByTestId('todo-entry-power_on_failed')).toBeInTheDocument();
  });

  it('does not hold the list while the spool picker is open, which is no dialog', async () => {
    const { rerender } = renderList(anyModelTodo(14));
    fireEvent.click(await screen.findByRole('button', { name: /^A3 - / }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Assign Spool' }));
    const picker = await screen.findByTestId('todo-assign-picker');
    fireEvent.change(within(picker).getByRole('textbox'), { target: { value: 'lava' } });
    // The rest of the list stays usable next to the picker, so it must not show stale
    // entries: a new one appears at once and the picker keeps its search.
    rerender(anyModelTodo(14, [entry({ kind: 'sensor_interlock', detail: 'Enclosure Door' })]));
    expect(await screen.findByTestId('todo-entry-sensor_interlock')).toBeInTheDocument();
    expect(within(screen.getByTestId('todo-assign-picker')).getByRole('textbox')).toHaveValue('lava');
    // And one that went is gone at once, not offered for a printer that moved on.
    rerender(anyModelTodo(14));
    await waitFor(() => expect(screen.queryByTestId('todo-entry-sensor_interlock')).toBeNull());
  });
  it('stays mounted when it empties, so the Queue page keeps the question; the empty text follows the question', async () => {
    const { rerender } = renderList(printerTodo([refill()]), <p data-testid="empty-card">Nothing to do</p>);
    fireEvent.click(screen.getByRole('button', { name: 'Refilled / Emptied' }));
    rerender(printerTodo([]));
    expect(screen.getByText(refillText)).toBeInTheDocument();
    expect(screen.queryByTestId('empty-card')).toBeNull();
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(await screen.findByTestId('empty-card')).toBeInTheDocument();
    expect(screen.queryByText(refillText)).toBeNull();
  });

  it('shows the empty text at once when nothing is open', () => {
    const { rerender } = renderList(printerTodo([refill()]), <p data-testid="empty-card">Nothing to do</p>);
    rerender(printerTodo([]));
    expect(screen.getByTestId('empty-card')).toBeInTheDocument();
  });

  it('does not let a dialog in another list hold this one back', async () => {
    const other = document.createElement('div');
    other.setAttribute('data-todo-modal-open', 'true');
    other.setAttribute('data-stray-marker', '');
    document.body.appendChild(other);
    const { rerender } = renderList(printerTodo([refill(), powerOff]));
    rerender(printerTodo([powerOff]));
    await waitFor(() => expect(screen.queryByTestId('todo-entry-plate_changer_empty')).toBeNull());
  });
});

describe('the panel and a dialog somewhere else on the page', () => {
  it('closes on Escape although another list on the page has a question open', async () => {
    server.use(http.get('/api/v1/queue/todo', () => HttpResponse.json(printerTodo([powerOff]))));
    client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const other = document.createElement('div');
    other.setAttribute('data-todo-modal-open', 'true');
    other.setAttribute('data-stray-marker', '');
    document.body.appendChild(other);
    rtlRender(wrap(<QueueTodoLauncher />));
    fireEvent.click(await screen.findByRole('button', { name: /To do: / }));
    expect(screen.getByRole('dialog', { name: 'To do' })).toBeInTheDocument();
    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'To do' })).toBeNull());
  });

  it('keeps an emptied list and its question while the question is open, then drops the panel', async () => {
    let todo = printerTodo([refill()]);
    server.use(http.get('/api/v1/queue/todo', () => HttpResponse.json(todo)));
    client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    rtlRender(wrap(<QueueTodoLauncher />));
    fireEvent.click(await screen.findByRole('button', { name: /To do: / }));
    fireEvent.click(await screen.findByRole('button', { name: 'Refilled / Emptied' }));
    todo = printerTodo([]);
    await client.invalidateQueries({ queryKey: ['queue-todo'] });
    expect(screen.getByText(refillText)).toBeInTheDocument();
    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'To do' })).toBeNull());
  });

  it('Escape closes the open spool picker first, then the panel', async () => {
    server.use(http.get('/api/v1/queue/todo', () => HttpResponse.json(printerTodo([entry({ ams_picture: pictureOf(7) })]))));
    client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    rtlRender(wrap(<QueueTodoLauncher />));
    fireEvent.click(await screen.findByRole('button', { name: /To do: / }));
    fireEvent.click(await screen.findByRole('button', { name: /^A3 - / }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Assign Spool' }));
    await screen.findByTestId('todo-assign-picker');
    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByTestId('todo-assign-picker')).toBeNull());
    expect(screen.getByRole('dialog', { name: 'To do' })).toBeInTheDocument();
    fireEvent.keyDown(document, { key: 'Escape' });
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'To do' })).toBeNull());
  });
});

describe('a dialog that cannot open', () => {
  it('leaves no marker and nothing to open later when the printers cannot be read', async () => {
    let printersOk = false;
    server.use(
      http.get('/api/v1/printers/', () => (printersOk ? HttpResponse.json([{ id: 7, name: 'Shelf X1C', model: 'X1C' }]) : HttpResponse.json({ detail: 'no' }, { status: 403 }))),
      http.get('/api/v1/printers/7/status', () => HttpResponse.json({ state: 'IDLE' })),
    );
    renderList(printerTodo([entry({ ams_picture: pictureOf(7) })]));
    fireEvent.click(await screen.findByRole('button', { name: /^A3 - / }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Configure' }));
    expect(await screen.findByText('Action failed')).toBeInTheDocument();
    expect(document.querySelector('[data-todo-modal-open]')).toBeNull();
    // Reading the printers later does not bring the dialog up.
    printersOk = true;
    await client.invalidateQueries({ queryKey: ['printers'] });
    await waitFor(() => expect(client.isFetching()).toBe(0));
    expect(screen.queryByTestId('configure-modal')).toBeNull();
    expect(document.querySelector('[data-todo-modal-open]')).toBeNull();
  });

  it('marks the set-up dialog only while it is on screen', async () => {
    server.use(
      http.get('/api/v1/printers/', () => HttpResponse.json([{ id: 7, name: 'Shelf X1C', model: 'X1C' }])),
      http.get('/api/v1/printers/7/status', () => HttpResponse.json({ state: 'IDLE' })),
    );
    renderList(printerTodo([entry({ ams_picture: pictureOf(7) })]));
    fireEvent.click(await screen.findByRole('button', { name: /^A3 - / }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Configure' }));
    await screen.findByTestId('configure-modal');
    expect(document.querySelector('[data-todo-modal-open]')).not.toBeNull();
  });

  it('leaves the spool picker open when Escape closes the set-up dialog over it', async () => {
    server.use(
      http.get('/api/v1/printers/', () => HttpResponse.json([{ id: 7, name: 'Shelf X1C', model: 'X1C' }])),
      http.get('/api/v1/printers/7/status', () => HttpResponse.json({ state: 'IDLE' })),
    );
    renderList(printerTodo([entry({ ams_picture: pictureOf(7) })]));
    fireEvent.click(await screen.findByRole('button', { name: /^A3 - / }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Assign Spool' }));
    await screen.findByTestId('todo-assign-picker');
    fireEvent.click(screen.getByRole('button', { name: /^A1 - / }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Configure' }));
    await screen.findByTestId('configure-modal');
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(screen.getByTestId('todo-assign-picker')).toBeInTheDocument();
  });

  it('opens no refill question for a printer without a capacity, and none later', () => {
    const { rerender } = renderList(printerTodo([refill({ plate_capacity: null })]));
    fireEvent.click(screen.getByRole('button', { name: 'Refilled / Emptied' }));
    expect(document.querySelector('[data-todo-modal-open]')).toBeNull();
    rerender(printerTodo([refill({ plate_capacity: 12 })]));
    expect(screen.queryByText(refillText)).toBeNull();
  });
});

describe('the start question wrapper', () => {
  it('adds no gap between the sections of the list', () => {
    renderList(printerTodo([powerOff]));
    expect(screen.getByTestId('queue-todo-list').firstElementChild).toHaveClass('contents');
  });
});

describe('Add spool in an "Any model" entry', () => {
  const noStock = { type: 'PLA', color: '#C8102E', color_name: 'Lava Red', no_stock: true };
  const pic = (id: number, name: string) => ({ ...pictureOf(id), printer_name: name, filaments: [noStock] });
  const todoOf = (pictures: QueueTodoPicture[]): QueueTodo => ({
    count: 1,
    groups: [{
      printer_id: null, printer_name: 'A1', target_model: 'A1', prepare: [],
      entries: [entry({ filaments: [noStock], printers: [{ id: 1, name: 'A1 Links' }], ams_pictures: pictures })],
    }],
  });

  it('pins the printer shown when it is used, so a refetch does not switch it', async () => {
    perms.granted = new Set(['inventory:update']);
    const { rerender } = renderList(todoOf([pic(1, 'A1 Links'), pic(2, 'A1 rechts')]));
    fireEvent.pointerDown(await screen.findByRole('button', { name: 'Add spool' }));
    rerender(todoOf([pic(2, 'A1 rechts'), pic(1, 'A1 Links')]));
    expect(screen.getByRole('button', { name: /A1 Links/, pressed: true })).toBeInTheDocument();
  });
});

describe('Start of a staged job', () => {
  const staged = (canStart: boolean) => printerTodo([entry({ kind: 'start_staged', jobs: [{ id: 14, name: 'Lamp', can_start: canStart }] })]);

  it('is left out for who may not start and whose groups hide what they cannot use', () => {
    perms.granted = new Set();
    perms.hide = true;
    renderList(staged(false));
    expect(screen.getByTestId('todo-entry-start_staged')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /Start Print/ })).toBeNull();
  });

  it('is greyed out for who may not start, without the hide option', () => {
    perms.granted = new Set();
    renderList(staged(false));
    expect(screen.getByRole('button', { name: /Start Print/ })).toBeDisabled();
  });

  it('stays for a job that can be started', () => {
    perms.granted = new Set(['queue:update_all']);
    perms.hide = true;
    renderList(staged(true));
    expect(screen.getByRole('button', { name: /Start Print/ })).toBeEnabled();
  });
});

describe('round 5', () => {
  it('shows a start question answered after the list emptied, and not later over other entries', async () => {
    let answer: (() => void) | undefined;
    server.use(
      http.post('/api/v1/queue/14/start', async () => {
        await new Promise<void>((resolve) => { answer = resolve; });
        return HttpResponse.json(
          { detail: { code: 'insufficient_filament', message: 'short', deficit: [{ slot_id: 1, required_grams: 40, remaining_grams: 12 }] } },
          { status: 409 },
        );
      }),
    );
    const { rerender } = renderList(printerTodo([entry({ kind: 'start_staged' })]), <div>Nothing to do</div>);
    fireEvent.click(await screen.findByRole('button', { name: /Start Print/ }));
    await waitFor(() => expect(answer).toBeDefined());
    rerender(printerTodo([]));
    expect(screen.getByText('Nothing to do')).toBeInTheDocument();
    answer!();
    // Answered now, where the user clicked: not kept back to come up later.
    expect(await screen.findByText('Insufficient filament')).toBeInTheDocument();
  });

  it('opens the set-up dialog when the printers are there although an earlier read failed', async () => {
    server.use(http.get('/api/v1/printers/', () => HttpResponse.json({ detail: 'down' }, { status: 500 })));
    renderList(printerTodo([entry({ ams_picture: pictureOf(7) })]));
    // Read before, then a refetch failed: the data is still there next to the error.
    client.setQueryData(['printers'], [{ id: 7, name: 'Shelf X1C', model: 'X1C' }]);
    await client.prefetchQuery({ queryKey: ['printers'], queryFn: () => Promise.reject(new Error('down')) });
    expect(client.getQueryState(['printers'])?.status).toBe('error');
    fireEvent.click(await screen.findByRole('button', { name: /^A3 - / }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Configure' }));
    expect(await screen.findByTestId('configure-modal')).toBeInTheDocument();
    expect(screen.queryByText('Action failed')).toBeNull();
  });

  it('pins the printer shown once the pinned one has left the pictures', async () => {
    const named = (id: number, name: string): QueueTodoPicture => ({ ...pictureOf(id), printer_name: name });
    const model = (pictures: QueueTodoPicture[]): QueueTodo => ({
      count: 1,
      groups: [{
        printer_id: null, printer_name: 'X1C', target_model: 'X1C', prepare: [],
        entries: [entry({ printers: pictures.map((p) => ({ id: p.printer_id, name: p.printer_name })), ams_pictures: pictures })],
      }],
    });
    const shown = () => screen.getAllByTestId('todo-ams-printer').find((b) => b.getAttribute('aria-pressed') === 'true')?.textContent;
    const { rerender } = renderList(model([named(7, 'Alpha'), named(8, 'Beta')]));
    fireEvent.pointerDown(screen.getAllByTestId('todo-ams-unit')[0]);
    rerender(model([named(8, 'Beta'), named(9, 'Gamma')]));
    expect(shown()).toMatch(/^Beta/);
    fireEvent.pointerDown(screen.getAllByTestId('todo-ams-unit')[0]);
    rerender(model([named(9, 'Gamma'), named(8, 'Beta')]));
    expect(shown()).toMatch(/^Beta/);
  });
});
