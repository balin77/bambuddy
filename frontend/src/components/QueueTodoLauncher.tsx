import { useEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import { useTranslation } from 'react-i18next';
import { ListChecks, X } from 'lucide-react';
import { useQueueTodo } from '../hooks/useQueueTodo';
import { useIsSidebarCompact } from '../hooks/useIsSidebarCompact';
import { useToast } from '../contexts/ToastContext';
import { QueueTodoList } from './QueueTodoList';

// Whether something opened from an entry (a dialog, a question, a slot menu) is up.
const dialogInPanel = () => !!document.querySelector('[data-todo-modal-open]');

// Nav button with the count of open "to do" entries and the panel listing
// them (#3615). Full-width bottom sheet on phones; from 768 px a floating
// panel, anchored top-right under the compact header or beside the sidebar.
// Renders nothing while the list is empty.
export function QueueTodoLauncher({
  className = '',
  sidebarExpanded = false,
}: {
  className?: string;
  /** The sidebar is open (w-64) rather than the icon rail (w-16); the panel sits beside it. */
  sidebarExpanded?: boolean;
}) {
  const { t } = useTranslation();
  const { data } = useQueueTodo();
  const [open, setOpen] = useState(false);
  const compactHeader = useIsSidebarCompact();
  const triggerRef = useRef<HTMLButtonElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);
  // The list shown. A refetch that empties it while a dialog opened from an
  // entry is up (Edit job, a new spool, a question) is held back until that
  // dialog closes: the empty list would unmount the panel and the dialog
  // with it, half filled in.
  const [shown, setShown] = useState(data);
  const holdBack = open && (data?.count ?? 0) === 0 && (shown?.count ?? 0) > 0 && dialogInPanel();
  if (data !== shown && !holdBack) setShown(data);
  const waiting = data !== shown;
  useEffect(() => {
    if (!waiting) return;
    // Take the newer list once the dialog is gone.
    const observer = new MutationObserver(() => {
      if (!dialogInPanel()) setShown(data);
    });
    observer.observe(document.body, { subtree: true, childList: true, attributes: true, attributeFilter: ['data-todo-modal-open'] });
    return () => observer.disconnect();
  }, [waiting, data]);
  const count = shown?.count ?? 0;
  const { setViewportRaised } = useToast();

  // On a phone the panel is a bottom sheet: what its actions report shows at the top.
  useEffect(() => {
    if (!open) return;
    setViewportRaised(true);
    return () => setViewportRaised(false);
  }, [open, setViewportRaised]);

  // An emptied list closes the panel, so it cannot reopen by itself later.
  useEffect(() => {
    if (count === 0) setOpen(false);
  }, [count]);

  // The panel covers the page (a sheet on a phone): the page does not scroll behind it.
  useEffect(() => {
    if (!open) return;
    const previous = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = previous;
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const trigger = triggerRef.current;
    closeRef.current?.focus();
    const onKey = (e: KeyboardEvent) => {
      // A dialog opened from an entry (new spool, slot set-up) takes the key itself.
      if (e.key === 'Escape' && !dialogInPanel()) setOpen(false);
    };
    document.addEventListener('keydown', onKey);
    return () => {
      document.removeEventListener('keydown', onKey);
      trigger?.focus();
    };
  }, [open]);

  if (count === 0) return null;

  return (
    <>
      <button
        ref={triggerRef}
        type="button"
        aria-expanded={open}
        aria-haspopup="dialog"
        onClick={() => setOpen((o) => !o)}
        className={`relative p-2 rounded-lg hover:bg-bambu-dark-tertiary transition-colors text-bambu-gray-light hover:text-white ${className}`}
        title={t('queueTodo.title')}
        aria-label={t('queueTodo.badgeLabel', { count })}
      >
        <ListChecks className="w-5 h-5" />
        <span
          data-testid="queue-todo-badge"
          className="absolute -top-0.5 -right-0.5 min-w-[16px] h-4 px-1 flex items-center justify-center text-[10px] font-bold rounded-full bg-yellow-500 text-black"
        >
          {count > 99 ? '99+' : count}
        </span>
      </button>
      {open && createPortal(
        <>
          <div className="fixed inset-0 z-[60] bg-black/50" onClick={() => setOpen(false)} />
          <div
            role="dialog"
            aria-modal="true"
            aria-label={t('queueTodo.title')}
            className={`fixed z-[61] inset-x-0 bottom-0 max-h-[85dvh] rounded-t-2xl md:inset-x-auto md:w-[28rem] md:max-w-[calc(100vw-2rem)] md:max-h-[80dvh] md:rounded-2xl bg-bambu-dark border border-bambu-dark-tertiary shadow-xl flex flex-col ${
              compactHeader ? 'md:bottom-auto md:top-16 md:right-4' : sidebarExpanded ? 'md:bottom-4 md:left-[17rem]' : 'md:bottom-4 md:left-[5rem]'
            }`}
          >
            <div className="flex items-center justify-between px-4 py-3 border-b border-bambu-dark-tertiary">
              <h2 className="text-base font-semibold text-white">{t('queueTodo.title')}</h2>
              <button
                ref={closeRef}
                type="button"
                onClick={() => setOpen(false)}
                className="p-2 -mr-2 rounded-lg hover:bg-bambu-dark-tertiary text-bambu-gray-light"
                aria-label={t('common.close')}
              >
                <X className="w-5 h-5" />
              </button>
            </div>
            {/* The sheet's foot clears a phone's home indicator; its scrolling stays inside it. */}
            <div data-testid="queue-todo-scroll" className="overflow-y-auto overscroll-contain p-4 pb-[calc(1rem_+_env(safe-area-inset-bottom))] md:pb-4 min-w-0">
              <QueueTodoList todo={shown} onNavigate={() => setOpen(false)} overlayZIndex="z-[70]" />
            </div>
          </div>
        </>,
        document.body,
      )}
    </>
  );
}
