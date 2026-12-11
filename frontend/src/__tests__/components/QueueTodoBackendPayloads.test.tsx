/**
 * Render QueueTodoList / QueueTodoLauncher from payloads the backend's
 * build_todo produced for a range of farm states (QueueTodoBackendPayloads.json).
 * Checks: no crash, no React key warning, count = entries,
 * every offered Print anyway (job, printer) reachable exactly once and
 * starting the job on that printer, Start of staged jobs unbound.
 */
import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import { screen, fireEvent, waitFor, within } from '@testing-library/react';
import { render } from '../utils';
import type { QueueTodo } from '../../api/client';
import { api } from '../../api/client';
import payloads from './QueueTodoBackendPayloads.json';

vi.mock('../../contexts/AuthContext', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../contexts/AuthContext')>();
  return {
    ...actual,
    useAuth: () => ({
      user: { id: 1, username: 'op', permissions: [] },
      authEnabled: false, loading: false, isAdmin: true,
      hasPermission: () => true, hasAnyPermission: () => true, canModify: () => true,
    }),
  };
});

import { QueueTodoList } from '../../components/QueueTodoList';
import { QueueTodoLauncher } from '../../components/QueueTodoLauncher';

const all = payloads as unknown as Record<string, QueueTodo>;
const errors: string[] = [];
vi.spyOn(console, 'error').mockImplementation((...args: unknown[]) => { errors.push(args.map(String).join(' ')); });
const calls: { id: number; printerId?: number }[] = [];
beforeEach(() => {
  calls.length = 0;
  vi.spyOn(api, 'startQueueItem').mockImplementation(async (id: number, opts?: { printerId?: number }) => {
    calls.push({ id, printerId: opts?.printerId });
    return {} as never;
  });
});
afterEach(() => { errors.length = 0; });

function expectedAnyway(todo: QueueTodo): Set<string> {
  const out = new Set<string>();
  for (const g of todo.groups) {
    for (const e of g.entries) {
      if (e.kind !== 'load_filament') continue;
      const noPrinter = g.printer_id == null && (e.ams_pictures ?? []).length === 0 && e.printers.length === 0;
      for (const j of e.jobs) {
        if (!j.can_start) continue;
        for (const p of j.short_only_printer_ids ?? []) out.add(`${j.id}@${p}`);
        if (j.short_only && ((j.short_only_printer_ids ?? []).length === 0 || noPrinter)) out.add(`${j.id}@-`);
      }
    }
  }
  return out;
}

const dupInView: string[] = [];
async function clickAllAnyway(): Promise<string[]> {
  const seen: string[] = [];
  dupInView.length = 0;
  const press = async () => {
    const view: string[] = [];
    for (const b of screen.queryAllByTestId('todo-print-anyway')) {
      const before = calls.length;
      fireEvent.click(b);
      await waitFor(() => expect(calls.length).toBe(before + 1));
      const c = calls[calls.length - 1];
      const k = `${c.id}@${c.printerId ?? '-'}`;
      if (view.includes(k)) dupInView.push(k);
      view.push(k);
      seen.push(k);
      await waitFor(() => expect(b).not.toBeDisabled());
    }
  };
  await press();
  // Every other picture of a model entry, one at a time.
  const switches = screen.queryAllByTestId('todo-ams-printer');
  for (let i = 0; i < switches.length; i++) {
    const sw = screen.queryAllByTestId('todo-ams-printer')[i];
    if (sw.getAttribute('aria-pressed') === 'true') continue;
    fireEvent.click(sw);
    await press();
  }
  return seen;
}

describe.each(Object.keys(all))('backend payload %s', (name) => {
  const todo = all[name];
  it('renders without errors, entries = count', () => {
    render(<QueueTodoList todo={todo} />);
    const entries = screen.queryAllByTestId(/^todo-entry-(print_paused|plate_clear|plate_changer_empty|sensor_interlock|power_on_failed|source_trashed|load_filament|start_staged)$/);
    expect(entries.length).toBe(todo.count);
    expect(errors.filter((e) => !e.includes('act('))).toEqual([]);
    // Headings: one per group shown.
    const list = screen.getByTestId('queue-todo-list');
    expect(within(list).getAllByRole('heading', { level: 3 }).length).toBe(todo.groups.length);
  });

  it('every offered Print anyway is reachable once, on the right printer', async () => {
    render(<QueueTodoList todo={todo} />);
    const seen = await clickAllAnyway();
    // Pictures switched back and forth may show a printer's button twice in `seen` only if offered twice.
    expect(dupInView).toEqual([]);
    expect(new Set(seen)).toEqual(expectedAnyway(todo));
  });

  it('Start of a staged job goes without a printer', async () => {
    render(<QueueTodoList todo={todo} />);
    const staged = todo.groups.flatMap((g) => g.entries.filter((e) => e.kind === 'start_staged').flatMap((e) => e.jobs.filter((j) => j.can_start)));
    const buttons = screen.queryAllByTestId('todo-entry-start_staged').flatMap((li) => within(li).queryAllByRole('button').filter((b) => !b.hasAttribute('disabled')));
    expect(buttons.length).toBe(staged.length);
    for (const b of buttons) {
      fireEvent.click(b);
      await waitFor(() => expect(calls.length).toBeGreaterThan(0));
      await waitFor(() => expect(b).not.toBeDisabled());
    }
    expect(calls.map((c) => c.printerId)).toEqual(staged.map(() => undefined));
    expect(new Set(calls.map((c) => c.id))).toEqual(new Set(staged.map((j) => j.id)));
  });
});

describe('launcher badge from backend payloads', () => {
  it.each(Object.keys(all))('%s badge equals count', async (name) => {
    vi.spyOn(api, 'getQueueTodo').mockResolvedValue(all[name]);
    render(<QueueTodoLauncher />);
    const badge = await screen.findByTestId('queue-todo-badge');
    expect(badge.textContent).toBe(String(all[name].count));
  });
});
