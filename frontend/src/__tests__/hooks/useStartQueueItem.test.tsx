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
});
