/**
 * An "Any <model>" group whose entries all ask for one printer is headed by
 * that printer's name instead of "Any <model>", and the entries do not name it again.
 */
import { describe, it, expect, vi } from 'vitest';
import { screen, within } from '@testing-library/react';
import { render } from '../utils';
import type { QueueTodo, QueueTodoEntry } from '../../api/client';

vi.mock('../../contexts/AuthContext', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../contexts/AuthContext')>();
  return {
    ...actual,
    useAuth: () => ({
      user: { id: 1, username: 'op', permissions: [] },
      authEnabled: false,
      loading: false,
      isAdmin: true,
      hasPermission: () => true,
      hasAnyPermission: () => true,
      canModify: () => true,
    }),
  };
});

import { QueueTodoList } from '../../components/QueueTodoList';

const load = (printers: { id: number; name: string }[], jobId = 20): QueueTodoEntry => ({
  kind: 'load_filament',
  jobs: [{ id: jobId, name: `Model job ${jobId}`, can_start: false }],
  filaments: [{ type: 'PLA', color: '#7B5545', color_name: 'Earth Brown', no_stock: false }],
  printers,
  detail: null,
});

const modelTodo = (entries: QueueTodoEntry[]): QueueTodo => ({
  count: entries.length,
  groups: [{ printer_id: null, printer_name: 'A1 Mini', target_model: 'A1 Mini', entries }],
});

const heading = () => within(screen.getByTestId('queue-todo-list')).getByRole('heading', { level: 3 });

describe('heading of an "Any <model>" group', () => {
  it('names the one printer every entry asks for', () => {
    render(<QueueTodoList todo={modelTodo([load([{ id: 7, name: 'MiniBobby' }]), load([{ id: 7, name: 'MiniBobby' }], 21)])} />);
    expect(heading()).toHaveTextContent('MiniBobby');
    expect(heading()).not.toHaveTextContent('Any A1 Mini');
    // Named once: the entries read "Load filament", as on a pinned printer.
    expect(screen.getAllByText('MiniBobby')).toHaveLength(1);
    expect(screen.getAllByTestId('todo-entry-load_filament')[0]).not.toHaveTextContent('Load filament on');
  });

  it('stays "Any <model>" when the entries ask for several printers', () => {
    render(<QueueTodoList todo={modelTodo([load([{ id: 7, name: 'MiniBobby' }, { id: 8, name: 'MiniAlice' }])])} />);
    expect(heading()).toHaveTextContent('Any A1 Mini');
    expect(screen.getByTestId('todo-entry-load_filament')).toHaveTextContent('Load filament on MiniBobby or MiniAlice');
  });

  it('stays "Any <model>" when two entries ask for different printers', () => {
    render(<QueueTodoList todo={modelTodo([load([{ id: 7, name: 'MiniBobby' }]), load([{ id: 8, name: 'MiniAlice' }], 21)])} />);
    expect(heading()).toHaveTextContent('Any A1 Mini');
  });

  it('stays "Any <model>" for an entry that names no printer', () => {
    render(<QueueTodoList todo={modelTodo([load([])])} />);
    expect(heading()).toHaveTextContent('Any A1 Mini');
  });
});
