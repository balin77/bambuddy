/**
 * A model job bound to its printer (printer_id and target_model
 * both set, e.g. by "Print anyway" or by the scheduler) opened from the To do
 * list with "Edit job", whose forced colour is not loaded on that printer.
 * The same job pinned keeps its forced colour on save (#3649); bound, it must too.
 */

import { describe, it, expect } from 'vitest';
import { screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { http, HttpResponse } from 'msw';
import { render } from '../utils';
import { server } from '../mocks/server';
import { PrintModal } from '../../components/PrintModal';

const PRINTERS = [
  { id: 1, name: 'A1 Mini North', model: 'A1M', ip_address: '10.0.0.1', enabled: true, is_active: true },
  { id: 2, name: 'A1 Mini South', model: 'A1M', ip_address: '10.0.0.2', enabled: true, is_active: true },
];

const STATUS = {
  connected: true,
  state: 'IDLE',
  ams: [
    {
      id: 0,
      tray: [
        { id: 0, tray_type: 'PLA', tray_color: 'FFFFFFFF', tray_info_idx: 'GFA00', tray_sub_brands: 'PLA Basic' },
        { id: 1, tray_type: 'PLA', tray_color: '00FF00FF', tray_info_idx: 'GFA00', tray_sub_brands: 'PLA Basic' },
      ],
    },
  ],
  vt_tray: [],
  ams_extruder_map: {},
};

const LAVA_RED = {
  type: 'PLA',
  color: '#C0392B',
  tray_info_idx: 'GFA01',
  subtype: 'Matte',
  color_name: 'Lava Red',
  rgba: 'C0392BFF',
  extra_colors: null,
  effect_type: null,
  spool_count: 2,
  remaining_grams: 1400,
};

const REQS = [
  { slot_id: 1, type: 'PLA', color: '#FFFFFF', tray_info_idx: 'GFA00', used_grams: 20, used_meters: 6 },
  { slot_id: 2, type: 'PLA', color: '#000000', tray_info_idx: 'GFA00', used_grams: 30, used_meters: 9 },
];

type Body = {
  printer_id: number;
  plate_id?: number | null;
  ams_mapping?: number[];
  filament_overrides?: Array<Record<string, unknown>>;
};
let posted: Body[];
let patched: Body[];

const PLATES = {
  is_multi_plate: true,
  plates: [1, 2].map((index) => ({
    index,
    name: `Plate ${index}`,
    has_thumbnail: false,
    thumbnail_url: null,
    objects: ['A'],
    filaments: [{ type: 'PLA', color: '#FFFFFF' }],
    print_time_seconds: 600,
    filament_used_grams: 50,
  })),
};


function mockBackend(
  opts: {
    flag?: boolean;
    loadedFirst?: boolean;
    status?: unknown;
    reqs?: unknown[];
    plates?: boolean;
    available?: unknown[];
  } = {},
) {
  posted = [];
  patched = [];
  server.use(
    http.get('/api/v1/settings/', () =>
      HttpResponse.json({
        filament_override_inventory: opts.flag ?? true,
        queue_loaded_filament_first: opts.loadedFirst ?? false,
      }),
    ),
    http.get('/api/v1/printers/', () => HttpResponse.json(PRINTERS)),
    http.get('/api/v1/printers/:id/status', () => HttpResponse.json(opts.status ?? STATUS)),
    http.get('/api/v1/printers/available-filaments', () => HttpResponse.json(opts.available ?? [])),
    http.get('/api/v1/printers/inventory-filaments', () =>
      HttpResponse.json({ inventory_available: true, filaments: [LAVA_RED] }),
    ),
    http.get('/api/v1/archives/:id', () => HttpResponse.json({ id: 1, sliced_for_model: null })),
    http.get('/api/v1/archives/:id/plates', () =>
      HttpResponse.json(opts.plates ? PLATES : { is_multi_plate: false, plates: [] }),
    ),
    http.get('/api/v1/archives/:id/filament-requirements', () => HttpResponse.json({ filaments: opts.reqs ?? REQS })),
    http.post('/api/v1/queue/', async ({ request }) => {
      posted.push((await request.json()) as Body);
      return HttpResponse.json({ id: posted.length, status: 'pending' });
    }),
    http.patch('/api/v1/queue/:id', async ({ request }) => {
      patched.push((await request.json()) as Body);
      return HttpResponse.json({ id: 9, status: 'pending' });
    }),
  );
}

const submit = (user: ReturnType<typeof userEvent.setup>) =>
  user.click(document.querySelector('button[type="submit"]') as HTMLElement);

const slotTrigger = async (slot: 1 | 2) =>
  (await waitFor(() => {
    const all = screen.getAllByRole('combobox', { name: /slot for/i });
    expect(all).toHaveLength(2);
    return all;
  }))[slot - 1];

describe('Edit job on a bound model job whose forced colour is not loaded', () => {
  const armyRed = { slot_id: 2, type: 'PLA', color: '#BF312E', color_name: 'Army Red', force_color_match: true };
  const job = (target_model: string | null) =>
    ({
      id: 9,
      printer_id: 1,
      target_model,
      status: 'pending',
      archive_id: 1,
      manual_start: false,
      plate_id: null,
      ams_mapping: null,
      skip_filament_check: false,
      filament_overrides: [armyRed],
    }) as never;

  const saveUnchanged = async (target_model: string | null) => {
    mockBackend();
    const user = userEvent.setup();
    render(<PrintModal mode="edit-queue-item" archiveId={1} archiveName="Bracket" queueItem={job(target_model)} onClose={() => {}} />);
    await user.click(await screen.findByRole('button', { name: /filament mapping/i }));
    await slotTrigger(2);
    await submit(user);
    await waitFor(() => expect(patched).toHaveLength(1));
    return patched[0];
  };

  it('pinned (control): the forced Army Red is kept', async () => {
    const body = await saveUnchanged(null);
    expect(body.filament_overrides).toEqual([expect.objectContaining({ slot_id: 2, color: '#BF312E', force_color_match: true })]);
  });

  it('bound to its printer: the forced Army Red is kept as well', async () => {
    const body = await saveUnchanged('A1M');
    expect(body.filament_overrides).toEqual([expect.objectContaining({ slot_id: 2, color: '#BF312E', force_color_match: true })]);
  });
});
