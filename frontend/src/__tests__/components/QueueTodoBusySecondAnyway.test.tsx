/**
 * A second "Print anyway" on a printer is refused with the plain 409
 * "This printer is busy now" after the shortage question was answered.
 */
import { describe, it, expect, vi } from 'vitest';
import { screen, fireEvent, waitFor, render as rtlRender } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { http, HttpResponse } from 'msw';
import { ToastProvider } from '../../contexts/ToastContext';
import { server } from '../mocks/server';
import { useStartQueueItem } from '../../hooks/useStartQueueItem';

function Starter() {
  const { startMutation, modals } = useStartQueueItem();
  return (
    <>
      {modals}
      <button type="button" disabled={startMutation.isPending} onClick={() => startMutation.mutate({ id: 14, printerId: 3 })}>
        anyway
      </button>
    </>
  );
}

describe('second Print anyway on a printer', () => {
  it('closes the question, toasts the reason, rereads the list and leaves the button usable', async () => {
    const calls: string[] = [];
    server.use(
      http.post('/api/v1/queue/14/start', ({ request }) => {
        const url = new URL(request.url);
        calls.push(url.search);
        if (!url.searchParams.get('skip_filament_check')) {
          return HttpResponse.json(
            { detail: { code: 'insufficient_filament', message: 'short', deficit: [{ slot_id: 1, required_grams: 40, remaining_grams: 12 }] } },
            { status: 409 },
          );
        }
        return HttpResponse.json({ detail: 'This printer is busy now — start the job once it is free' }, { status: 409 });
      }),
    );
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const invalidate = vi.spyOn(client, 'invalidateQueries');
    rtlRender(
      <QueryClientProvider client={client}>
        <ToastProvider>
          <Starter />
        </ToastProvider>
      </QueryClientProvider>,
    );
    fireEvent.click(screen.getByRole('button', { name: 'anyway' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Print Anyway' }));
    expect(await screen.findByText(/Failed to start print \(This printer is busy now/)).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByText('Insufficient filament')).toBeNull());
    expect(invalidate).toHaveBeenCalledWith({ queryKey: ['queue-todo'] });
    expect(screen.getByRole('button', { name: 'anyway' })).not.toBeDisabled();
    expect(calls).toEqual(['?printer_id=3', '?skip_filament_check=true&printer_id=3']);
  });
});
