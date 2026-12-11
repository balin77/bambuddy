/**
 * A short-only job listed in a closed load entry.
 * Payloads from the real build_todo: printer 7, J1 misses Orange (fits the free
 * slot), J2 misses Yellow (closes the bundle, goes to `more`), J3 has its Red
 * loaded in A2 but too short (5 g of 40 g). `open13` is the same without J2:
 * J3 then joins through `_take` and the entry explains its short spool.
 */
import { describe, it, expect, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import { render } from '../utils';
import type { QueueTodo } from '../../api/client';
import payloads from './QueueTodoShortOnlyInEntry.json';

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

const all = payloads as unknown as Record<string, QueueTodo>;

describe('short-only job listed in a closed load entry', () => {
  it('open bundle (control): the entry says why J3 waits', () => {
    render(<QueueTodoList todo={all.open13} />);
    const entry = screen.getByTestId('todo-entry-load_filament');
    expect(within(entry).getByTestId('todo-short').textContent).toMatch(/Not enough PLA Red: A2 has 5\W*g/);
  });

  it('closed bundle: the entry says why J3 waits (its Red spool is short)', () => {
    render(<QueueTodoList todo={all.closed123} />);
    const entry = screen.getByTestId('todo-entry-load_filament');
    // Today J3 is only listed as "job3 (PLA Red)", like a filament to load; no short line, the picture keeps A2.
    expect(within(entry).queryAllByTestId('todo-short').length).toBe(1);
  });

  it('closed bundle: Print anyway names J3 in an entry that lists J1 and J3', () => {
    render(<QueueTodoList todo={all.closed123} />);
    const entry = screen.getByTestId('todo-entry-load_filament');
    expect(within(entry).getAllByTestId('todo-entry-job').map((li) => li.textContent)).toEqual(['jobPLA Orange'.replace('job', 'job1'), 'job3PLA Red']);
    const buttons = within(entry).getAllByTestId('todo-print-anyway');
    expect(buttons.length).toBe(1);
    expect(buttons[0].getAttribute('aria-label')).toContain('job3');
  });
});
