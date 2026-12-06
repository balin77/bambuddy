/**
 * Scanning a spool's label into a slot of a To do entry, the picker's layout
 * there and the spools it offers: those of the filament the entry needs,
 * read as the queue reads a loaded tray (type and colour, a forced colour
 * strictly).
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { screen, waitFor, fireEvent, within, render as rtlRender } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { http, HttpResponse } from 'msw';
import { ToastProvider } from '../../contexts/ToastContext';
import { server } from '../mocks/server';
import type { QueueTodoPicture, QueueTodoPictureSlot } from '../../api/client';

const granted = new Set(['inventory:update', 'inventory:create', 'printers:filament', 'queue:read_all']);

vi.mock('../../contexts/AuthContext', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../contexts/AuthContext')>();
  return {
    ...actual,
    useAuth: () => ({
      user: { id: 1, username: 'op', permissions: [] },
      authEnabled: true,
      loading: false,
      isAdmin: false,
      hasPermission: (p: string) => granted.has(p),
      hideUnpermitted: false,
      hasAnyPermission: (...ps: string[]) => ps.some((p) => granted.has(p)),
      canModify: () => true,
    }),
  };
});

import { PictureWithActions } from '../../components/QueueTodoSlotActions';
import { AssignSpoolModal } from '../../components/AssignSpoolModal';

type Incoming = NonNullable<QueueTodoPictureSlot['incoming']>;
const lavaRed: Incoming = { filament_index: 0, type: 'PLA', color: '#C8102E', color_name: 'Lava Red', required_g: 100, stock_count: 2 };

function slot(trayId: number, overrides: Partial<QueueTodoPictureSlot> = {}): QueueTodoPictureSlot {
  return {
    ams_id: 0, tray_id: trayId, is_ht: false, is_external: false, ams_type: 1, type: 'PLA', color: '#FFFFFF',
    extra_colors: '', effect_type: '', subtype: '', color_name: '', tray_sub_brands: '', tray_info_idx: '',
    remaining_g: null, remain_percent: null, rfid: false, state: 'keep', incoming: null, ...overrides,
  };
}

function pictureFor(incoming: Incoming): QueueTodoPicture {
  return {
    printer_id: 7,
    printer_name: 'Shelf P1S right',
    compact: false,
    unplaced: [],
    units: [{
      ams_id: 0, ams_type: 1, kind: 'ams', nozzle: null, collapsed: false,
      slots: [slot(0), slot(1), slot(2, { type: '', color: '', state: 'empty', incoming })],
    }],
  };
}

function spool(id: number, extra: Record<string, unknown> = {}) {
  return {
    id, material: 'PLA', subtype: 'PolyTerra', brand: 'Polymaker', color_name: 'Lava Red', rgba: 'C8102EFF',
    label_weight: 1000, weight_used: 0, storage_location: 'Shelf B2', archived_at: null, slicer_filament_name: 'PLA', ...extra,
  };
}

const RED = 214; // the colour the job needs
const NEAR_RED = 215; // a few shades off: similar, but an eye tells it apart
const BLUE = 300;
const PETG_RED = 301;
const NO_COLOUR = 302;
const spools = [
  spool(RED),
  spool(NEAR_RED, { rgba: 'D41A38FF', color_name: 'Cherry' }),
  spool(BLUE, { rgba: '0000FFFF', color_name: 'Blue' }),
  spool(PETG_RED, { material: 'PETG', subtype: 'HF', slicer_filament_name: 'PETG' }),
  spool(NO_COLOUR, { rgba: null, color_name: null }),
];

function setup(opts: { spoolman?: boolean; spoolmanSpools?: unknown[]; spools?: unknown[]; assignStatus?: number } = {}) {
  const sent: { path: string; body: unknown }[] = [];
  server.use(
    http.get('/api/v1/inventory/spools', () => HttpResponse.json(opts.spools ?? spools)),
    http.get('/api/v1/inventory/assignments', () => HttpResponse.json([])),
    http.get('/api/v1/settings/', () => HttpResponse.json({})),
    http.get('/api/v1/spoolman/status', () => HttpResponse.json({ enabled: !!opts.spoolman, connected: !!opts.spoolman, url: 'http://sm' })),
    http.get('/api/v1/spoolman/inventory/spools', () => HttpResponse.json(opts.spoolmanSpools ?? [])),
    http.get('/api/v1/spoolman/inventory/slot-assignments', () => HttpResponse.json([])),
    http.post('/api/v1/inventory/assignments', async ({ request }) => {
      const body = await request.json();
      sent.push({ path: 'assign', body });
      if (opts.assignStatus) return HttpResponse.json({ detail: 'Cannot assign an archived spool' }, { status: opts.assignStatus });
      return HttpResponse.json({ id: 1, ...(body as object), pending_config: true });
    }),
    http.post('/api/v1/spoolman/inventory/slot-assignments', async ({ request }) => {
      sent.push({ path: 'spoolman', body: await request.json() });
      return HttpResponse.json({ id: 9 });
    }),
    http.post('/api/v1/printers/7/refresh-status', () => HttpResponse.json({})),
  );
  return sent;
}

function renderActions(incoming: Incoming = lavaRed) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return rtlRender(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <ToastProvider>
          <PictureWithActions picture={pictureFor(incoming)} filaments={[]} overlayZIndex="z-[70]" />
        </ToastProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

async function openPicker(incoming: Incoming = lavaRed) {
  renderActions(incoming);
  fireEvent.click(await screen.findByRole('button', { name: /^A3 - / }));
  fireEvent.click(await screen.findByRole('menuitem', { name: 'Assign Spool' }));
  return screen.findByTestId('todo-assign-picker');
}

// jsdom has no camera: a scan goes through the photo fallback with a stubbed decoder.
function scanLabel(rawValue: string) {
  vi.stubGlobal('createImageBitmap', vi.fn().mockResolvedValue({ width: 10, height: 10, close: vi.fn() }));
  vi.stubGlobal('BarcodeDetector', class { detect = vi.fn().mockResolvedValue([{ rawValue }]); });
  const input = document.querySelector('input[type="file"]') as HTMLInputElement;
  fireEvent.change(input, { target: { files: [new File(['qr'], 'qr.jpg', { type: 'image/jpeg' })] } });
}

async function startScan() {
  await screen.findAllByTestId('todo-assign-spool');
  fireEvent.click(screen.getByRole('button', { name: 'Scan a spool QR' }));
  await screen.findByRole('button', { name: /take photo/i });
}

const listedIds = () =>
  screen.getAllByTestId('todo-assign-spool').map((row) => Number(row.textContent?.match(/Spool #(\d+)/)?.[1]));

beforeEach(() => {
  vi.unstubAllGlobals();
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('scanning a label into the slot of a To do entry', () => {
  it('assigns the scanned spool to the slot of the entry and says so once, in a toast above the panel', async () => {
    const sent = setup();
    await openPicker();
    await startScan();
    scanLabel(`http://farm.local/inventory?spool=${RED}`);
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toEqual({ path: 'assign', body: { spool_id: RED, printer_id: 7, ams_id: 0, tray_id: 2, move: true } });
    // The picker closes; the toast, above the To do panel, says what happened, and the entry does not repeat it.
    await waitFor(() => expect(screen.queryByTestId('todo-assign-picker')).toBeNull());
    expect(screen.getByTestId('toast-viewport')).toHaveTextContent('Assigned. Slot will configure when you insert the spool.');
    expect(screen.getAllByText('Assigned. Slot will configure when you insert the spool.')).toHaveLength(1);
  });

  it('says in the scanner why a scanned spool could not be assigned, and keeps the picker open', async () => {
    const sent = setup({ assignStatus: 400 });
    await openPicker();
    await startScan();
    scanLabel(`http://farm.local/inventory?spool=${RED}`);
    await waitFor(() => expect(sent).toHaveLength(1));
    const picker = screen.getByTestId('todo-assign-picker');
    expect(await within(picker).findByText('Failed to assign spool: Cannot assign an archived spool')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /take photo/i })).toBeInTheDocument();
    expect(screen.queryByTestId('todo-assign-done')).toBeNull();
  });

  it('does not show a failed scan again as the list\'s error after Back', async () => {
    const sent = setup({ assignStatus: 400 });
    const picker = await openPicker();
    await startScan();
    scanLabel(`http://farm.local/inventory?spool=${RED}`);
    await waitFor(() => expect(sent).toHaveLength(1));
    await within(picker).findByText('Failed to assign spool: Cannot assign an archived spool');
    fireEvent.click(within(picker).getByRole('button', { name: 'Back' }));
    await screen.findAllByTestId('todo-assign-spool');
    expect(screen.queryByTestId('todo-assign-error')).toBeNull();
  });

  it('asks before assigning a scanned spool of another colour, and assigns it once confirmed', async () => {
    const sent = setup();
    await openPicker();
    await startScan();
    scanLabel(`http://farm.local/inventory?spool=${BLUE}`);
    expect(await screen.findByText('Colour does not match')).toBeInTheDocument();
    expect(screen.getByText(/Spool #300 is Blue; the job needs PLA Lava Red\. Assign it anyway\?/)).toBeInTheDocument();
    expect(sent).toHaveLength(0);
    fireEvent.click(screen.getByRole('button', { name: 'Assign Anyway' }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0].body).toEqual({ spool_id: BLUE, printer_id: 7, ams_id: 0, tray_id: 2, move: true });
  });

  it('assigns nothing when the colour question is cancelled, and goes on scanning', async () => {
    const sent = setup();
    await openPicker();
    await startScan();
    scanLabel(`http://farm.local/inventory?spool=${BLUE}`);
    fireEvent.click(await screen.findByRole('button', { name: 'Cancel' }));
    await waitFor(() => expect(screen.queryByText('Colour does not match')).toBeNull());
    expect(sent).toHaveLength(0);
    expect(screen.getByRole('button', { name: /take photo/i })).toBeInTheDocument();
  });

  it('asks about the material of a scanned spool of another type', async () => {
    const sent = setup();
    await openPicker();
    await startScan();
    scanLabel(`http://farm.local/inventory?spool=${PETG_RED}`);
    expect(await screen.findByText('Material mismatch')).toBeInTheDocument();
    expect(sent).toHaveLength(0);
  });

  it('asks before assigning a scanned Spoolman spool of another colour', async () => {
    const sent = setup({ spoolman: true, spoolmanSpools: [spool(41), spool(42, { rgba: '0000FFFF', color_name: 'Blue' })] });
    await openPicker();
    await startScan();
    scanLabel('web+spoolman:s-42');
    expect(await screen.findByText('Colour does not match')).toBeInTheDocument();
    expect(sent).toHaveLength(0);
    fireEvent.click(screen.getByRole('button', { name: 'Assign Anyway' }));
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0]).toEqual({ path: 'spoolman', body: { spoolman_spool_id: 42, printer_id: 7, ams_id: 0, tray_id: 2, move: true } });
  });
});

describe('the layout of the picker in a To do entry', () => {
  it('puts scanning at the top, with the search, and the spools below it', async () => {
    setup();
    const picker = await openPicker();
    await screen.findAllByTestId('todo-assign-spool');
    const bar = within(picker).getByTestId('assign-search-scan');
    const scanButton = within(bar).getByRole('button', { name: 'Scan a spool QR' });
    const list = within(picker).getByTestId('todo-assign-list');
    expect(bar.compareDocumentPosition(list) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(within(bar).getByRole('textbox', { name: 'Search spools...' })).toBeInTheDocument();
    // One way to scan, the one at the top.
    expect(within(picker).getAllByRole('button', { name: 'Scan a spool QR' })).toEqual([scanButton]);
  });

  it('is the bar of the printer card dialog', async () => {
    setup();
    rtlRender(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <ToastProvider>
          <AssignSpoolModal isOpen onClose={() => {}} printerId={7} amsId={0} trayId={2} trayInfo={{ type: 'PLA', color: 'C8102E', location: 'A3' }} />
        </ToastProvider>
      </QueryClientProvider>,
    );
    const bar = await screen.findByTestId('assign-search-scan');
    expect(within(bar).getByRole('button', { name: 'Scan a spool QR' })).toBeInTheDocument();
  });
});

describe('the spools a To do entry offers', () => {
  it('lists only spools of the type and colour the job needs: a similar colour counts, another type, colour or none does not', async () => {
    setup();
    await openPicker();
    await screen.findAllByTestId('todo-assign-spool');
    expect(listedIds().sort()).toEqual([RED, NEAR_RED]);
  });

  it('lists only the very colour when the job forces the colour match', async () => {
    setup();
    await openPicker({ ...lavaRed, forced: true });
    await screen.findAllByTestId('todo-assign-spool');
    expect(listedIds()).toEqual([RED]);
  });

  it('shows the empty state and the new spool, not other spools, when none matches', async () => {
    setup({ spools: [spool(BLUE, { rgba: '0000FFFF', color_name: 'Blue' }), spool(PETG_RED, { material: 'PETG' })] });
    await openPicker();
    expect(await screen.findByTestId('todo-assign-none')).toHaveTextContent('No matching spool in the inventory.');
    expect(screen.queryAllByTestId('todo-assign-spool')).toHaveLength(0);
    expect(screen.getByRole('button', { name: 'Add new spool' })).toBeEnabled();
  });

  it('shows every spool when asked, and asks before one of another colour goes in', async () => {
    const sent = setup();
    await openPicker();
    await screen.findAllByTestId('todo-assign-spool');
    fireEvent.click(screen.getByLabelText('Show all spools'));
    expect(listedIds().sort()).toEqual([RED, NEAR_RED, BLUE, PETG_RED, NO_COLOUR].sort());
    const blue = screen.getAllByTestId('todo-assign-spool').find((row) => row.textContent?.includes(`Spool #${BLUE}`))!;
    fireEvent.click(within(blue).getByRole('button', { name: /Assign spool/ }));
    expect(await screen.findByText('Colour does not match')).toBeInTheDocument();
    expect(sent).toHaveLength(0);
  });

  it('filters Spoolman spools by type and colour too', async () => {
    setup({
      spoolman: true,
      spoolmanSpools: [spool(41), spool(42, { rgba: '0000FFFF' }), spool(43, { material: 'PETG' })],
    });
    await openPicker();
    await screen.findAllByTestId('todo-assign-spool');
    expect(listedIds()).toEqual([41]);
  });
});

describe('the printer card dialog', () => {
  it('assigns a scanned spool of another colour without asking: no job wants a colour there', async () => {
    const sent = setup();
    rtlRender(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <ToastProvider>
          <AssignSpoolModal isOpen onClose={() => {}} printerId={7} amsId={0} trayId={2} trayInfo={{ type: 'PLA', material: 'PLA', color: 'C8102E', location: 'A3' }} />
        </ToastProvider>
      </QueryClientProvider>,
    );
    fireEvent.click(await screen.findByRole('button', { name: 'Scan a spool QR' }));
    await screen.findByRole('button', { name: /take photo/i });
    await waitFor(() => expect(document.querySelector('input[type="file"]')).not.toBeNull());
    // The spool list has loaded before the label is read.
    await new Promise((r) => setTimeout(r, 50));
    scanLabel(`http://farm.local/inventory?spool=${BLUE}`);
    await waitFor(() => expect(sent).toHaveLength(1));
    expect(sent[0].body).toEqual({ spool_id: BLUE, printer_id: 7, ams_id: 0, tray_id: 2, move: true });
    expect(screen.queryByText('Colour does not match')).toBeNull();
  });
});
