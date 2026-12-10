/**
 * Editing a model job that "Print anyway" bound to one printer.
 *
 * The row has a printer and keeps its model until it goes out. Opened as an
 * "Any <model>" job, saving would send printer_id null and unbind it, so the
 * decision to print on the short spool there was lost on any edit.
 */

import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { describe, it, expect, vi, beforeEach } from 'vitest';

import { render } from '../utils';
import { server } from '../mocks/server';

const mockShowToast = vi.fn();

vi.mock('../../contexts/ToastContext', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../../contexts/ToastContext')>();
  return { ...actual, useToast: () => ({ showToast: mockShowToast }) };
});

import { PrintModal } from '../../components/PrintModal';

const queueItem = {
  id: 9, printer_id: 1, target_model: 'X1C', archive_id: 1, position: 1, scheduled_time: null, require_previous_success: false,
  auto_off_after: false, gcode_injection: false, manual_start: false, ams_mapping: null, plate_id: null,
  bed_levelling: true, flow_cali: false, vibration_cali: true, layer_inspect: false, timelapse: false,
  use_ams: true, status: 'pending', started_at: null, completed_at: null, error_message: null, skip_filament_check: true,
  created_at: '2024-01-01T00:00:00Z', archive_name: 'Edit Print', archive_thumbnail: null,
  printer_name: 'X1 Carbon', print_time_seconds: 3600, batch_id: null, batch_name: null,
};

describe('PrintModal edit of a bound model job', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    server.use(
      http.get('/api/v1/printers/', () =>
        HttpResponse.json([
          { id: 1, name: 'X1 Carbon', model: 'X1C', ip_address: '192.168.1.100', enabled: true, is_active: true },
          { id: 2, name: 'X1 Other', model: 'X1C', ip_address: '192.168.1.101', enabled: true, is_active: true },
        ]),
      ),
      http.get('/api/v1/printers/:id/status', () => HttpResponse.json({ connected: true, state: 'IDLE', ams: [], vt_tray: [] })),
      http.get('/api/v1/archives/:id', () => HttpResponse.json({ id: 1, sliced_for_model: null })),
      http.get('/api/v1/archives/:id/plates', () => HttpResponse.json({ is_multi_plate: false, plates: [] })),
      http.get('/api/v1/archives/:id/filament-requirements', () => HttpResponse.json({ filaments: [] })),
    );
  });

  it('saves it on its printer', async () => {
    let sent: Record<string, unknown> | null = null;
    server.use(
      http.patch('/api/v1/queue/:id', async ({ request }) => {
        sent = (await request.json()) as Record<string, unknown>;
        return HttpResponse.json({ id: 9, status: 'pending' });
      }),
    );
    const user = userEvent.setup();
    const onClose = vi.fn();
    render(
      <PrintModal mode="edit-queue-item" archiveId={1} archiveName="Edit Print" queueItem={queueItem as never} onClose={onClose} onSuccess={vi.fn()} />,
    );

    await user.click(await screen.findByRole('button', { name: /save/i }));

    await waitFor(() => expect(onClose).toHaveBeenCalled());
    // Neither field is sent: the backend keeps the binding and the model, so an
    // empty plate changer or a refused upload still hands the job back to its pool.
    expect(sent).not.toBeNull();
    expect(sent).not.toHaveProperty('printer_id');
    expect(sent).not.toHaveProperty('target_model');
  });
});
