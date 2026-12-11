/**
 * The start of a queue item with its "Print anyway" question (#3659), shared
 * by the Queue page and the To do list.
 */
import { describe, it, expect, vi } from 'vitest';
import { screen, fireEvent, waitFor, render as rtlRender } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { http, HttpResponse, delay } from 'msw';
import { ToastProvider } from '../../contexts/ToastContext';
import { server } from '../mocks/server';
import { useStartQueueItem } from '../../hooks/useStartQueueItem';

function Starter() {
  const { startMutation, modals } = useStartQueueItem();
  return (
    <>
      {modals}
      <button type="button" onClick={() => startMutation.mutate({ id: 14 })}>start</button>
    </>
  );
}

function renderStarter() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  const invalidate = vi.spyOn(client, 'invalidateQueries');
  rtlRender(
    <QueryClientProvider client={client}>
      <ToastProvider>
        <Starter />
      </ToastProvider>
    </QueryClientProvider>,
  );
  return invalidate;
}

const shortage = () =>
  HttpResponse.json(
    { detail: { code: 'insufficient_filament', message: 'short', deficit: [{ slot_id: 1, required_grams: 40, remaining_grams: 12 }] } },
    { status: 409 },
  );

describe('useStartQueueItem', () => {
  it('reads the To do list again when a start is refused', async () => {
    server.use(http.post('/api/v1/queue/14/start', () => HttpResponse.json({ detail: 'Item is not pending' }, { status: 400 })));
    const invalidate = renderStarter();
    fireEvent.click(screen.getByRole('button', { name: 'start' }));
    expect(await screen.findByText(/Failed to start print/)).toBeInTheDocument();
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['queue-todo'] });
  });

  it('sends the answer to the shortage question once', async () => {
    const calls: string[] = [];
    server.use(
      http.post('/api/v1/queue/14/start', async ({ request }) => {
        const url = new URL(request.url);
        calls.push(url.search);
        if (!url.searchParams.get('skip_filament_check')) return shortage();
        await delay(200);
        return HttpResponse.json({ id: 14 });
      }),
    );
    renderStarter();
    fireEvent.click(screen.getByRole('button', { name: 'start' }));
    const confirm = await screen.findByRole('button', { name: 'Print Anyway' });
    fireEvent.click(confirm);
    await waitFor(() => expect(screen.getByRole('button', { name: /Loading/ })).toBeDisabled());
    fireEvent.click(screen.getByRole('button', { name: /Loading/ }));
    await waitFor(() => expect(screen.queryByText('Insufficient filament')).toBeNull());
    expect(calls).toEqual(['', '?skip_filament_check=true']);
  });

  it.each([
    ['not found', 404, 'Queue item not found'],
    ['already being dispatched', 409, 'Item is being dispatched'],
  ])('closes the shortage question when its answer is refused (%s), the toast says why', async (_name, status, detail) => {
    server.use(
      http.post('/api/v1/queue/14/start', ({ request }) =>
        new URL(request.url).searchParams.get('skip_filament_check')
          ? HttpResponse.json({ detail }, { status })
          : shortage(),
      ),
    );
    renderStarter();
    fireEvent.click(screen.getByRole('button', { name: 'start' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Print Anyway' }));
    expect(await screen.findByText(/Failed to start print/)).toBeInTheDocument();
    // Left open it would offer the same start again.
    expect(screen.queryByText('Insufficient filament')).toBeNull();
  });

  it('closes the missing-filament question when its answer is refused', async () => {
    server.use(
      http.post('/api/v1/queue/14/start', ({ request }) =>
        new URL(request.url).searchParams.get('skip_filament_check')
          ? HttpResponse.json({ detail: 'Item is not pending' }, { status: 400 })
          : HttpResponse.json({ detail: { code: 'unmatched_filament', message: 'x', missing: ['PETG Black'] } }, { status: 409 }),
      ),
    );
    renderStarter();
    fireEvent.click(screen.getByRole('button', { name: 'start' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Print Anyway' }));
    expect(await screen.findByText(/Failed to start print/)).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Print Anyway' })).toBeNull();
  });

  it('names a short spool in the missing-filament question, which its answer also skips', async () => {
    server.use(
      http.post('/api/v1/queue/14/start', () =>
        HttpResponse.json(
          {
            detail: {
              code: 'unmatched_filament',
              missing: ['PETG Red'],
              deficit: [{ slot_id: 2, required_grams: 505, remaining_grams: 196 }],
            },
          },
          { status: 409 },
        ),
      ),
    );
    renderStarter();
    fireEvent.click(screen.getByRole('button', { name: 'start' }));
    expect(await screen.findByText(/PETG Red/)).toBeInTheDocument();
    expect(screen.getByText(/Slot 2: needs 505 g, 196 g remaining/)).toBeInTheDocument();
  });

  it('names a held short spool by its slot label', async () => {
    server.use(
      http.post('/api/v1/queue/14/start', () =>
        HttpResponse.json(
          {
            detail: {
              code: 'insufficient_filament',
              deficit: [
                { slot_id: 0, slot_label: 'A2 + A3', required_grams: 40, remaining_grams: 25, printer_name: 'X1C-1' },
              ],
            },
          },
          { status: 409 },
        ),
      ),
    );
    renderStarter();
    fireEvent.click(screen.getByRole('button', { name: 'start' }));
    expect(await screen.findByText(/X1C-1: Slot A2 \+ A3: needs 40 g, 25 g remaining/)).toBeInTheDocument();
  });
});
