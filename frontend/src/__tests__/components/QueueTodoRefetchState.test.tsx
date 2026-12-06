/**
 * What is open inside a To do entry survives a refetch (#3726): an entry that
 * appears above it does not remount it, and an "Any <model>" entry keeps the
 * printer the user works on when the list puts another printer first.
 */
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { screen, fireEvent, within, render as rtlRender } from '@testing-library/react';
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
    printer_id: printerId,
    printer_name: name,
    compact: false,
    unplaced: [],
    filaments: [lavaRed],
    units: [{
      ams_id: 0, ams_type: 1, kind: 'ams', nozzle: null, collapsed: false,
      slots: [slot(0), slot(1), slot(2, { state: 'out', incoming }), slot(3)],
    }],
  };
}

const job = { id: 5, name: 'Bracket', can_start: false, short_only: false, short_only_printer_ids: [] };

function entry(kind: QueueTodoEntry['kind'], more: Partial<QueueTodoEntry> = {}): QueueTodoEntry {
  return {
    kind, jobs: [job], filaments: kind === 'load_filament' ? [lavaRed] : [], printers: [], detail: null,
    priority: null, priority_hours: null, plate_capacity: null, ...more,
  };
}

const printerTodo = (entries: QueueTodoEntry[]): QueueTodo => ({
  count: entries.length,
  groups: [{ printer_id: 7, printer_name: 'P1S right', target_model: null, entries, prepare: [] }],
});

const modelTodo = (pictures: QueueTodoPicture[]): QueueTodo => ({
  count: 1,
  groups: [{
    printer_id: null, printer_name: 'A1', target_model: 'A1', prepare: [],
    entries: [entry('load_filament', { printers: [{ id: 1, name: 'A1 Links' }], ams_pictures: pictures })],
  }],
});

function setup() {
  server.use(
    http.get('/api/v1/inventory/spools', () => HttpResponse.json([])),
    http.get('/api/v1/inventory/assignments', () => HttpResponse.json([])),
    http.get('/api/v1/settings/', () => HttpResponse.json({})),
    http.get('/api/v1/spoolman/status', () => HttpResponse.json({ enabled: false, connected: false, url: '' })),
    http.get('/api/v1/queue/', () => HttpResponse.json([])),
  );
}

function renderList(todo: QueueTodo) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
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

beforeEach(setup);

describe('a refetch keeps what is open in an entry', () => {
  it('keeps the picker and its search when a plate to clear appears above the load entry', async () => {
    const { rerender } = renderList(printerTodo([entry('load_filament', { ams_picture: pictureOf(7, 'P1S right') })]));
    await openPicker();
    rerender(printerTodo([entry('plate_clear'), entry('load_filament', { ams_picture: pictureOf(7, 'P1S right') })]));
    // The list stays as it was while the picker is open; the new entry comes with the picker's end.
    expect(screen.queryByTestId('todo-entry-plate_clear')).toBeNull();
    const picker = screen.getByTestId('todo-assign-picker');
    expect(within(picker).getByRole('textbox')).toHaveValue('lava');
    fireEvent.click(within(picker).getByRole('button', { name: 'Back' }));
    expect(await screen.findByTestId('todo-entry-plate_clear')).toBeInTheDocument();
    expect(screen.queryByTestId('todo-assign-picker')).toBeNull();
  });

  it('keeps the printer worked on when a refetch puts another printer first', async () => {
    const { rerender } = renderList(modelTodo([pictureOf(1, 'A1 Links'), pictureOf(2, 'A1 rechts')]));
    await openPicker();
    rerender(modelTodo([pictureOf(2, 'A1 rechts'), pictureOf(1, 'A1 Links')]));
    expect(screen.getByRole('button', { name: /A1 Links/, pressed: true })).toBeInTheDocument();
    expect(within(screen.getByTestId('todo-assign-picker')).getByRole('textbox')).toHaveValue('lava');
  });

  it('follows the list while nothing in the picture was touched', () => {
    const { rerender } = renderList(modelTodo([pictureOf(1, 'A1 Links'), pictureOf(2, 'A1 rechts')]));
    rerender(modelTodo([pictureOf(2, 'A1 rechts'), pictureOf(1, 'A1 Links')]));
    expect(screen.getByRole('button', { name: /A1 rechts/, pressed: true })).toBeInTheDocument();
  });
});
