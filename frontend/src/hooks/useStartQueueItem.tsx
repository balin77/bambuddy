import { useState } from 'react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import { api, ApiError } from '../api/client';
import { ConfirmModal } from '../components/ConfirmModal';
import { useToast } from '../contexts/ToastContext';
import { QUEUE_TODO_KEY } from './useQueueTodo';

type Deficit = {
  slot_id: number;
  // A slot named as the "To do" list names it ("A2", "A2 + A3"), in place of the file's slot.
  slot_label?: string | null;
  required_grams: number | null;
  remaining_grams: number | null;
  filament_type?: string | null;
  printer_name?: string | null;
};

// Start a staged queue item with the "Print anyway" confirmations for a
// filament deficit (#1496) or a filament the printer has no tray for (#2799).
// Shared by the queue page and the "To do" list (#3615). Render `modals`
// somewhere in the tree; `overlayZIndex` lifts them above a surrounding panel.
// `printerId` starts an "Any <model>" job on that printer; the confirmation
// then speaks of that printer and its answer starts the job there.
export function useStartQueueItem(overlayZIndex?: string) {
  const { t } = useTranslation();
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const [short, setShort] = useState<{ itemId: number; printerId?: number; deficit: Deficit[] } | null>(null);
  const [missing, setMissing] = useState<{
    itemId: number;
    printerId?: number;
    missing: string[];
    deficit: Deficit[];
  } | null>(null);

  const startMutation = useMutation({
    mutationFn: ({ id, skipFilamentCheck, printerId }: { id: number; skipFilamentCheck?: boolean; printerId?: number }) =>
      api.startQueueItem(id, { skipFilamentCheck, printerId }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['queue'] });
      queryClient.invalidateQueries({ queryKey: QUEUE_TODO_KEY });
      showToast(t('queue.toast.released'));
      setShort(null);
      setMissing(null);
    },
    onError: (error: unknown, variables) => {
      // A refused start says something changed under the list (the job was
      // started, edited or removed elsewhere): the To do list reads it again.
      queryClient.invalidateQueries({ queryKey: QUEUE_TODO_KEY });
      if (error instanceof ApiError && error.status === 409 && error.code === 'insufficient_filament') {
        setShort({ itemId: variables.id, printerId: variables.printerId, deficit: (error.detail?.deficit ?? []) as Deficit[] });
        return;
      }
      if (error instanceof ApiError && error.status === 409 && error.code === 'unmatched_filament') {
        // Its Print anyway also answers a short spool, so the short spools come along.
        setMissing({
          itemId: variables.id,
          printerId: variables.printerId,
          missing: (error.detail?.missing ?? []) as string[],
          deficit: (error.detail?.deficit ?? []) as Deficit[],
        });
        return;
      }
      // A refused answer to a question ends it: the question would offer the
      // same start again, and the toast says what went wrong.
      setShort(null);
      setMissing(null);
      // The translated failure, plus the backend's own reason when it sent
      // a plain-string detail with a 4xx (not a structured or server error).
      const base = t('queue.toast.startFailed');
      const reason =
        error instanceof ApiError && error.status >= 400 && error.status < 500 && !error.code && !error.detail
          ? error.message
          : '';
      showToast(reason ? `${base} (${reason})` : base, 'error');
    },
  });

  const deficitLines = (deficit: Deficit[]) =>
    deficit
      .map((d) => {
        const line = t('queue.filamentShort.lineItem', {
          slot: d.slot_label || d.slot_id,
          required: d.required_grams == null ? t('queue.filamentShort.unknown') : Math.round(d.required_grams),
          remaining: d.remaining_grams == null ? t('queue.filamentShort.unknown') : Math.round(d.remaining_grams),
        });
        // An "any model" job lists each printer of the model (#3659).
        return d.printer_name ? `${d.printer_name}: ${line}` : line;
      })
      .join('\n');

  const modals = (
    <>
      {short && (
        <ConfirmModal
          title={t('queue.filamentShort.confirmTitle')}
          message={
            t('queue.filamentShort.confirmIntro') + '\n\n' + deficitLines(short.deficit)
          }
          confirmText={t('queue.filamentShort.printAnyway')}
          variant="warning"
          overlayZIndex={overlayZIndex}
          // The answer is sent once: the dialog waits for it instead of taking a second click.
          isLoading={startMutation.isPending}
          onConfirm={() => startMutation.mutate({ id: short.itemId, skipFilamentCheck: true, printerId: short.printerId })}
          onCancel={() => setShort(null)}
        />
      )}
      {missing && (
        <ConfirmModal
          title={t('queue.filamentMissing.confirmTitle')}
          message={
            t('queue.filamentMissing.confirmIntro') + '\n\n' + missing.missing.join('\n') +
            (missing.deficit.length
              ? '\n\n' + t('queue.filamentShort.confirmIntro') + '\n\n' + deficitLines(missing.deficit)
              : '')
          }
          confirmText={t('queue.filamentShort.printAnyway')}
          variant="warning"
          overlayZIndex={overlayZIndex}
          // The answer is sent once: the dialog waits for it instead of taking a second click.
          isLoading={startMutation.isPending}
          onConfirm={() => startMutation.mutate({ id: missing.itemId, skipFilamentCheck: true, printerId: missing.printerId })}
          onCancel={() => setMissing(null)}
        />
      )}
    </>
  );

  // Whether a question is up: a panel around it leaves Escape to it.
  return { startMutation, modals, modalOpen: short !== null || missing !== null };
}
