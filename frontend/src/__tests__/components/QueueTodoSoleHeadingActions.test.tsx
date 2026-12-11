/**
 * The "Any <model>" heading that names its one printer,
 * under refetches while a question is open, and the error paths of the
 * actions under it (Print anyway refused as busy, Refill refused).
 */
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { screen, waitFor, fireEvent, within } from '@testing-library/react';
import { QueryClient } from '@tanstack/react-query';
import { http, HttpResponse } from 'msw';
import { render } from '../utils';
import { server } from '../mocks/server';
import type { QueueTodo, QueueTodoEntry, QueueTodoFilament, QueueTodoPicture } from '../../api/client';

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
      hasAnyPermission: () => true,
      canModify: () => true,
    }),
  };
});

import { QueueTodoList } from '../../components/QueueTodoList';

const lavaRed: QueueTodoFilament = {
  type: 'PLA', color: '#C8102E', color_name: 'Lava Red', no_stock: false, short: true, required_grams: 505, short_trays: [],
};

function pictureOf(printerId: number, printerName: string): QueueTodoPicture {
  return {
    printer_id: printerId,
    printer_name: printerName,
    compact: false,
    unplaced: [],
    units: [{
      ams_id: 0, ams_type: 1, kind: 'ams', nozzle: null, collapsed: false,
      slots: [{
        ams_id: 0, tray_id: 2, is_ht: false, is_external: false, ams_type: 1, type: 'PLA', color: '#C8102E',
        extra_colors: '', effect_type: '', subtype: '', color_name: 'Lava Red', tray_sub_brands: '', tray_info_idx: '',
        remaining_g: 196, remain_percent: null, rfid: true, state: 'out',
        incoming: { filament_index: 0, type: 'PLA', color: '#C8102E', color_name: 'Lava Red', required_g: 505, stock_count: null },
      }],
    }],
  };
}

type Job = QueueTodoEntry['jobs'][number];
const left = { id: 1, name: 'P1S left' };
const right = { id: 2, name: 'P1S right' };

function modelTodo(printers: { id: number; name: string }[], shortOn: number[]): QueueTodo {
  const job: Job = { id: 30, name: 'Lamp', can_start: true, short_only: true, short_only_printer_ids: shortOn };
  return {
    count: 1,
    groups: [{
      printer_id: null,
      printer_name: 'P1S',
      target_model: 'P1S',
      entries: [{
        kind: 'load_filament',
        jobs: [job],
        filaments: [lavaRed],
        printers,
        detail: null,
        priority: null,
        priority_hours: null,
        plate_capacity: null,
        ams_pictures: printers.map((p) => pictureOf(p.id, p.name)),
      }],
      prepare: [],
    }],
  };
}

const heading = () => screen.getByTestId('queue-todo-list').querySelector('section h3') as HTMLElement;
const todoInvalidated = (spy: ReturnType<typeof vi.spyOn>) =>
  spy.mock.calls.some(([filters]) => JSON.stringify((filters as { queryKey?: unknown })?.queryKey) === '["queue-todo"]');

let spy: ReturnType<typeof vi.spyOn>;
beforeEach(() => {
  spy = vi.spyOn(QueryClient.prototype, 'invalidateQueries');
});
afterEach(() => spy.mockRestore());

describe('QueueTodoList sole-printer heading', () => {
  it('Print anyway under the sole heading starts on that printer; a busy refusal is told and the list read again', async () => {
    const calls: string[] = [];
    server.use(
      http.post('/api/v1/queue/30/start', ({ request }) => {
        calls.push(new URL(request.url).search);
        return HttpResponse.json({ detail: 'This printer is busy now — start the job once it is free' }, { status: 409 });
      }),
    );
    render(<QueueTodoList todo={modelTodo([left], [1])} />);
    expect(heading()).toHaveTextContent('P1S left');
    fireEvent.click(screen.getByTestId('todo-print-anyway'));
    await waitFor(() => expect(calls).toEqual(['?printer_id=1']));
    await waitFor(() => expect(screen.getByText(/printer is busy now/)).toBeInTheDocument());
    expect(screen.queryByText('Insufficient filament')).not.toBeInTheDocument();
    expect(todoInvalidated(spy)).toBe(true);
  });

  it('keeps the heading while the start question is open, and follows the refetch once it is answered', async () => {
    server.use(
      http.post('/api/v1/queue/30/start', () =>
        HttpResponse.json(
          { detail: { code: 'insufficient_filament', message: 'short', deficit: [{ slot_id: 1, required_grams: 505, remaining_grams: 196, printer_name: 'P1S left' }] } },
          { status: 409 },
        )),
    );
    const { rerender } = render(<QueueTodoList todo={modelTodo([left], [1])} />);
    fireEvent.click(screen.getByTestId('todo-print-anyway'));
    expect(await screen.findByText('Insufficient filament')).toBeInTheDocument();
    // A second printer joins while the question is up: the list is held.
    rerender(<QueueTodoList todo={modelTodo([left, right], [1, 2])} />);
    expect(heading()).toHaveTextContent('P1S left');
    fireEvent.click(screen.getByRole('button', { name: /cancel/i }));
    await waitFor(() => expect(heading()).toHaveTextContent('Any P1S'));
  });

  it('Refill refused reads the list again and says why', async () => {
    server.use(
      http.post('/api/v1/printers/1/refill-plates', () =>
        HttpResponse.json({ detail: 'Printer has no plate changer' }, { status: 400 })),
    );
    const todo: QueueTodo = {
      count: 1,
      groups: [{
        printer_id: 1,
        printer_name: 'Alpha',
        target_model: null,
        entries: [{ kind: 'plate_changer_empty', jobs: [{ id: 10, name: 'Benchy', can_start: false }], filaments: [], printers: [], detail: null, plate_capacity: 5 }],
      }],
    };
    render(<QueueTodoList todo={todo} />);
    const buttons = screen.getAllByRole('button', { name: /refill|refilled/i });
    fireEvent.click(buttons[0]);
    const dialog = await screen.findByRole('dialog').catch(() => null);
    const confirm = dialog
      ? within(dialog).getAllByRole('button').find((b) => /refill|refilled/i.test(b.textContent ?? ''))
      : undefined;
    fireEvent.click(confirm ?? screen.getAllByRole('button', { name: /refill|refilled/i }).at(-1)!);
    await waitFor(() => expect(screen.getByText(/no plate changer/)).toBeInTheDocument());
    expect(todoInvalidated(spy)).toBe(true);
  });
});
