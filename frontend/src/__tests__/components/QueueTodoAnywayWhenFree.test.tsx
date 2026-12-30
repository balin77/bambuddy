/**
 * A short spool on a printer that is printing: "Print anyway" is not offered
 * there, so the list says when it will be, and the amount is what the running
 * print leaves.
 */
import { describe, it, expect } from 'vitest';
import { screen } from '@testing-library/react';
import { render } from '../utils';
import type { QueueTodo, QueueTodoEntry } from '../../api/client';
import { QueueTodoList } from '../../components/QueueTodoList';

type Job = QueueTodoEntry['jobs'][number];

function todo(job: Partial<Job>, printing: number | null): QueueTodo {
  return {
    count: 1,
    groups: [{
      printer_id: 6,
      printer_name: 'Sol P1s links',
      printer_model: 'P1S',
      target_model: null,
      target_location: null,
      entries: [{
        kind: 'load_filament',
        jobs: [{ id: 449, name: 'Twisted25', can_start: false, short_only: false, short_only_printer_ids: [], ...job }],
        filaments: [{
          type: 'PLA', color: '#777E71', color_name: 'Muted Green', no_stock: false, short: true, required_grams: 613,
          short_trays: [{ ams_id: 255, tray_id: 0, remaining_grams: 43, printing_grams: printing }],
        }],
        detail: null,
        printers: [],
        priority: null,
        priority_hours: null,
      }],
    }],
  } as unknown as QueueTodo;
}

const show = (data: QueueTodo) => render(<QueueTodoList todo={data} />);

describe('Print anyway on a printer that is printing', () => {
  it('says when it will be possible and what the running print takes', () => {
    show(todo({ anyway_when_free: true }, 290));
    expect(screen.getByTestId('todo-anyway-when-free')).toHaveTextContent('“Print Anyway” is possible once the printer is free.');
    expect(screen.queryByTestId('todo-print-anyway')).toBeNull();
    expect(screen.getByTestId('todo-short')).toHaveTextContent(
      /has 43 g, the job needs 613 g \(the 290 g of the current print are already taken off\)$/,
    );
  });

  it('keeps quiet with the button there, and without a running print', () => {
    show(todo({ can_start: true, short_only: true, short_only_printer_ids: [6] }, null));
    expect(screen.getByTestId('todo-print-anyway')).toBeInTheDocument();
    expect(screen.queryByTestId('todo-anyway-when-free')).toBeNull();
    expect(screen.getByTestId('todo-short')).toHaveTextContent(/the job needs 613 g$/);
  });
});
