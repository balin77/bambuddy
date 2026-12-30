import { useEffect, useId, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { useTranslation } from 'react-i18next';
import i18n from 'i18next';
import { Palette, Pause, Play, ShieldAlert, PowerOff, Loader2, Layers, Trash2, RotateCcw } from 'lucide-react';
import { api, ApiError } from '../api/client';
import type {
  QueueTodo,
  QueueTodoEntry,
  QueueTodoFilament,
  QueueTodoGroup,
  QueueTodoHintSlot,
  QueueTodoKind,
  QueueTodoPaused,
  QueueTodoPausedSlot,
  QueueTodoPicture,
  QueueTodoPrepare,
  QueueTodoSlotHint,
} from '../api/client';
import { useToast } from '../contexts/ToastContext';
import { PlateClearedIcon } from './icons/PlateClearedIcon';
import { ConfirmModal } from './ConfirmModal';
import { QUEUE_TODO_KEY } from '../hooks/useQueueTodo';
import { useStartQueueItem } from '../hooks/useStartQueueItem';
import { usePermissionGate } from '../hooks/usePermissionGate';
import { useHeldWhileDialog } from '../hooks/useHeldWhileDialog';
import { AmsPicture, AmsPictures } from './QueueTodoAmsPicture';
import { PictureWithActions } from './QueueTodoSlotActions';
import { AddSpoolActions, JobActions, PowerOnAgain } from './QueueTodoEntryActions';
import { PausedActions } from './QueueTodoPausedActions';
import { formatAssignmentSlotLabel, formatSlotLabel, onePerPrinter } from '../utils/amsHelpers';
import { getColorName } from '../utils/colors';
import { formatDuration } from '../utils/date';

const KIND_ICON: Record<QueueTodoKind, React.ComponentType<{ className?: string }>> = {
  print_paused: Pause,
  plate_clear: PlateClearedIcon,
  plate_changer_empty: Layers,
  source_trashed: Trash2,
  load_filament: Palette,
  start_staged: Play,
  sensor_interlock: ShieldAlert,
  power_on_failed: PowerOff,
  previous_failed: RotateCcw,
};

const KIND_TEXT_KEY: Record<QueueTodoKind, string> = {
  print_paused: 'queueTodo.kind.printPaused',
  plate_clear: 'queueTodo.kind.plateClear',
  plate_changer_empty: 'queueTodo.kind.plateChangerEmpty',
  source_trashed: 'queueTodo.kind.sourceTrashed',
  load_filament: 'queueTodo.kind.loadFilament',
  start_staged: 'queueTodo.kind.startStaged',
  sensor_interlock: 'queueTodo.kind.sensorInterlock',
  power_on_failed: 'queueTodo.kind.powerOnFailed',
  previous_failed: 'queueTodo.kind.previousFailed',
};

// How many printers of an "Any <model>" entry show their hint before "+N more".
const HINT_PRINTERS_SHOWN = 3;

type TFn = (key: string, options?: Record<string, unknown>) => string;

// A slot as the Printers page names it: its label (an external input as the
// printer card names it, "Ext-n" on a rack printer), and for a loaded one the
// filament, with the colour named the way the printer card names it.
function slotText(t: TFn, slot: QueueTodoHintSlot, printerModel?: string | null): string {
  const label = slot.is_external
    ? formatAssignmentSlotLabel({ ams_id: slot.ams_id, tray_id: slot.tray_id, printer_model: printerModel })
    : formatSlotLabel(slot.ams_id, slot.tray_id, slot.is_ht, slot.is_external, slot.ams_type);
  if (!slot.type) return label;
  const color = slot.color ? getColorName(slot.color, slot.tray_sub_brands || null, slot.tray_info_idx) : '';
  const filament = [slot.type, color].filter(Boolean).join(' ');
  // A spool to replace says what it has left.
  if (typeof slot.remaining_grams === 'number') {
    return t('queueTodo.slotHint.withGrams', { label, filament, remaining: formatGrams(slot.remaining_grams) });
  }
  return `${label} (${filament})`;
}

// The number in the interface language. The unit is part of the translated
// strings, behind a non-breaking space, so "30 g" never wraps between the two.
function formatGrams(grams: number): string {
  return Math.round(grams).toLocaleString(i18n.language);
}

// The label of a tray of a short filament. The tray's own slot in the entry's
// hint knows if it is an AMS-HT or an AMS 3H; without it the ids and the
// printer's model say, as the printer card names the slot, the external
// inputs of a rack printer included.
function trayLabel(tray: { ams_id: number; tray_id: number }, slots: QueueTodoHintSlot[], printerModel?: string | null): string {
  const slot = slots.find((s) => s.ams_id === tray.ams_id && s.tray_id === tray.tray_id);
  if (slot && !slot.is_external) return formatSlotLabel(slot.ams_id, slot.tray_id, slot.is_ht, slot.is_external, slot.ams_type);
  return formatAssignmentSlotLabel({ ams_id: tray.ams_id, tray_id: tray.tray_id, printer_model: printerModel });
}

// "Not enough PLA Lava Red: A2 has 12 g, the job needs 30 g". A pooled amount
// (AMS Filament Backup counts every spool of the filament together) is the sum;
// an amount that is not known for every tray is left out, and so is a job
// amount that is not known.
function shortText(t: TFn, f: QueueTodoFilament, slots: QueueTodoHintSlot[], printerModel?: string | null): string {
  const filament = [f.type, f.color_name].filter(Boolean).join(' ');
  const trays = f.short_trays ?? [];
  if (trays.length === 0) return t('queueTodo.short.plain', { filament });
  const where = trays.map((tray) => trayLabel(tray, slots, printerModel)).join(' + ');
  const amounts = trays.map((tray) => tray.remaining_grams);
  if (amounts.some((g) => typeof g !== 'number')) return t('queueTodo.short.in', { filament, slots: where });
  const remaining = formatGrams((amounts as number[]).reduce((a, b) => a + b, 0));
  const pooled = trays.length > 1;
  const needs = typeof f.required_grams === 'number';
  const key = `queueTodo.short.${pooled ? 'have' : 'has'}Grams${needs ? 'Needs' : ''}`;
  const text = t(key, { filament, slots: where, remaining, required: needs ? formatGrams(f.required_grams as number) : '' });
  // The running print is booked on the spool once it ends: without a word the
  // amount would not match the one the spool shows elsewhere.
  const printing = trays.reduce((sum, tray) => sum + (tray.printing_grams ?? 0), 0);
  return printing > 0 ? `${text} ${t('queueTodo.short.afterPrint', { grams: formatGrams(printing) })}` : text;
}

function stateText(t: TFn, state: QueueTodoSlotHint['state'], slots: QueueTodoHintSlot[], printerModel?: string | null): string {
  if (state === 'all_needed') return t('queueTodo.slotHint.allNeeded');
  const key = { free: 'free', replaceable: 'replaceable', replace: 'replace' }[state];
  return t(`queueTodo.slotHint.${key}`, { slots: slots.map((s) => slotText(t, s, printerModel)).join(', ') });
}

interface HintText {
  // Set when the printer's filaments go on nozzles: the printer name then
  // stands on a line of its own and the parts hang under it.
  nozzles: boolean;
  lines: string[];
}

// The lines one printer's hint is shown as: one per nozzle on a dual-nozzle
// printer (even when only one of its nozzles is meant), else one; then the
// jobs whose filaments are unknown.
function hintText(t: TFn, hint: QueueTodoSlotHint, printerModel?: string | null): HintText {
  const nozzleName = (n: 'left' | 'right') => t(n === 'left' ? 'printModal.leftNozzleTooltip' : 'printModal.rightNozzleTooltip');
  const nozzles = hint.by_nozzle.length > 0;
  const lines = nozzles
    ? hint.by_nozzle.map((part) => t('queueTodo.slotHint.labelled', { label: nozzleName(part.nozzle), text: stateText(t, part.state, part.slots, printerModel) }))
    : [stateText(t, hint.state, hint.slots, printerModel)];
  if (hint.unknown_jobs > 0) lines.push(t('queueTodo.slotHint.unknownJobs', { count: hint.unknown_jobs }));
  return { nozzles, lines };
}

// The name of a filament: its type and colour name, the colour code when it
// has no name. Empty when the filament says nothing.
function filamentName(f: QueueTodoFilament): string {
  return [f.type, f.color_name || f.color].filter(Boolean).join(' ');
}

// "PETG Black (left nozzle) (no stock)", as the filament list of an entry names it.
function filamentText(t: TFn, f: QueueTodoFilament): string {
  let text = filamentName(f);
  if (f.nozzle === 0 || f.nozzle === 1) {
    text += ` (${t(f.nozzle === 1 ? 'printModal.leftNozzleTooltip' : 'printModal.rightNozzleTooltip')})`;
  }
  return f.no_stock ? `${text} (${t('queueTodo.noStock')})` : text;
}

// The lines of a group that have something to say: one that lists no filament
// is left out, so "needs" never stands alone.
function prepareLines(group: QueueTodoGroup): QueueTodoPrepare[] {
  return (group.prepare ?? []).filter((line) => line.filaments.some((f) => filamentName(f) !== ''));
}

// A filament as a chip: its colour dot and its name, as an entry lists it; a
// short spool says so, it is not a filament to load.
function FilamentChip({ filament }: { filament: QueueTodoFilament }) {
  const { t } = useTranslation();
  return (
    <span data-testid="todo-filament-chip" className="inline-flex items-center gap-1 min-w-0 max-w-full">
      {filament.color && (
        <span
          role="img"
          title={filament.color_name || filament.color}
          aria-label={filament.color_name || filament.color}
          className="inline-block flex-shrink-0 w-2.5 h-2.5 rounded-full border border-white/30"
          style={{ backgroundColor: filament.color }}
        />
      )}
      <span className="break-words">
        {filament.short
          ? t('queueTodo.short.plain', { filament: filamentText(t, filament) })
          : filamentText(t, filament)}
      </span>
    </span>
  );
}

// What to prepare for a printer's next jobs: quiet rows under its entries (#3640).
// ``first`` when the group has no entries above them: no rule and no gap then.
function PrepareRows({ lines, first, printerModel }: { lines: QueueTodoPrepare[]; first: boolean; printerModel?: string | null }) {
  const { t } = useTranslation();
  const titleId = useId();
  return (
    <div data-testid="todo-prepare" className={first ? 'space-y-1' : 'mt-1 border-t border-bambu-dark-tertiary pt-2 space-y-1'}>
      <h4 id={titleId} className="text-[11px] font-medium uppercase tracking-wide text-bambu-gray">{t('queueTodo.prepare.title')}</h4>
      <ul aria-labelledby={titleId} className="space-y-1.5">
        {lines.map((line, i) => (
          <li key={line.job.id} data-testid="todo-prepare-row" className="min-w-0 text-xs text-bambu-gray">
            <div className="break-words">
              {t(i === 0 ? 'queueTodo.prepare.next' : 'queueTodo.prepare.then', {
                job: line.job.name,
                filaments: line.filaments.filter((f) => filamentName(f) !== '').map((f) => filamentText(t, f)).join(', '),
              })}
            </div>
            {line.ams_picture && (
              <div className="mt-1.5">
                <AmsPicture picture={line.ams_picture} filaments={line.filaments} />
              </div>
            )}
            {!line.ams_picture && line.slot_hint && (
              <div data-testid="todo-prepare-hint" className="space-y-0.5 text-bambu-gray">
                {hintText(t, line.slot_hint, printerModel).lines.map((text, i) => <div key={i} className="break-words">{text}</div>)}
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

function SlotHints({ entry, printerModel }: { entry: QueueTodoEntry; printerModel?: string | null }) {
  const { t } = useTranslation();
  const [expanded, setExpanded] = useState(false);
  if (entry.slot_hint) {
    return (
      <div data-testid="todo-slot-hint" className="space-y-0.5 text-xs text-bambu-gray-light">
        {hintText(t, entry.slot_hint, printerModel).lines.map((line, i) => <div key={i} className="break-words">{line}</div>)}
      </div>
    );
  }
  const hints = entry.slot_hints ?? [];
  if (hints.length === 0) return null;
  const shown = expanded ? hints : hints.slice(0, HINT_PRINTERS_SHOWN);
  const hidden = hints.length - shown.length;
  const nameOf = (id: number) => entry.printers.find((p) => p.id === id)?.name ?? '';
  return (
    <div data-testid="todo-slot-hints" className="space-y-0.5 text-xs text-bambu-gray-light">
      {shown.map((hint) => {
        const { nozzles, lines } = hintText(t, hint, printerModel);
        // One line: "X1C-2: Free: A2". With nozzles: the name alone, then the
        // lines. Whatever follows the name's line is indented under it.
        const head = nozzles ? nameOf(hint.printer_id) : t('queueTodo.slotHint.labelled', { label: nameOf(hint.printer_id), text: lines[0] });
        const rest = nozzles ? lines : lines.slice(1);
        return (
          <div key={hint.printer_id} className="break-words" data-testid="todo-slot-hint-printer">
            <div>{head}</div>
            {rest.map((line, i) => <div key={i} className="pl-3">{line}</div>)}
          </div>
        );
      })}
      {hints.length > HINT_PRINTERS_SHOWN && (
        <button
          type="button"
          aria-expanded={expanded}
          onClick={() => setExpanded((v) => !v)}
          className="text-bambu-green hover:underline"
        >
          {expanded ? t('queueTodo.slotHint.less') : t('queueTodo.slotHint.more', { count: hidden })}
        </button>
      )}
    </div>
  );
}

const slotLabel = (slot: QueueTodoPausedSlot) =>
  formatSlotLabel(slot.ams_id, slot.tray_id, slot.is_ht, slot.is_external, slot.ams_type);

// "PLA Lava Red" for what a slot's tray reports; null for an empty slot.
const slotFilament = (slot: QueueTodoPausedSlot | null) =>
  slot?.type
    ? [slot.type, slot.color ? getColorName(slot.color, slot.tray_sub_brands || null, slot.tray_info_idx) : ''].filter(Boolean).join(' ')
    : null;

// The file, how far it got and how long it still has; parts the printer did not report are left out.
function pausedProgressLine(paused: QueueTodoPaused, t: (key: string, options?: Record<string, unknown>) => string): string {
  return [
    paused.job_name,
    paused.progress != null ? `${Math.round(paused.progress)}%` : null,
    paused.remaining_minutes != null ? t('queueTodo.printPaused.remaining', { time: formatDuration(paused.remaining_minutes * 60) }) : null,
  ].filter(Boolean).join(' \u00b7 ');
}

// The slots a runout's picture marks as run out, as the picture labels them.
function ranOutSlots(picture: QueueTodoPicture): string[] {
  return picture.units.flatMap((u) => u.slots.filter((s) => s.state === 'ran_out'))
    .map((s) => formatSlotLabel(s.ams_id, s.tray_id, s.is_ht, s.is_external, s.ams_type));
}

// A runout's picture with the colour of each filament to load named the way
// the printer card names a colour, where the file gave it no name (#3648).
function withColorNames(picture: QueueTodoPicture): QueueTodoPicture {
  return {
    ...picture,
    units: picture.units.map((unit) => ({
      ...unit,
      slots: unit.slots.map((slot) => (slot.incoming && !slot.incoming.color_name && slot.incoming.color
        ? { ...slot, incoming: { ...slot.incoming, color_name: getColorName(slot.incoming.color) } }
        : slot)),
    })),
  };
}

// What the paused print waits for, in a sentence; null when the printer gave no reason.
function pausedCauseText(paused: QueueTodoPaused, t: (key: string, options?: Record<string, unknown>) => string): string | null {
  // With the picture, the slots are named and the picture shows what goes there.
  const shown = paused.ams_picture ? ranOutSlots(paused.ams_picture) : [];
  if (shown.length > 0) return t('queueTodo.printPaused.runoutPicture', { slots: shown.join(', ') });
  switch (paused.cause) {
    case 'runout_ams': {
      const { ran_out: ranOut, expected } = paused;
      // What to load is what ran out. A slot that reports no type says nothing about it, and the
      // expected slot's own filament is not what ran out, so that case reads as "matching filament".
      const filament = slotFilament(ranOut) ?? t('queueTodo.printPaused.anyFilament');
      if (ranOut && expected) {
        return t('queueTodo.printPaused.runoutBoth', { ranOut: slotLabel(ranOut), filament, expected: slotLabel(expected) });
      }
      if (expected) return t('queueTodo.printPaused.runoutExpected', { filament, expected: slotLabel(expected) });
      if (ranOut) return t('queueTodo.printPaused.runoutRanOut', { ranOut: slotLabel(ranOut) });
      return t('queueTodo.printPaused.runoutUnknown');
    }
    case 'runout_external':
      return t('queueTodo.printPaused.runoutExternal');
    case 'error': {
      const base = paused.error?.description || t('queueTodo.printPaused.errorCode', { code: paused.error?.code ?? '' });
      return paused.more_errors > 0 ? `${base} ${t('queueTodo.printPaused.moreErrors', { count: paused.more_errors })}` : base;
    }
    default:
      return null;
  }
}

// What a load entry with a picture is called: a short spool is replaced,
// several filaments are counted, one is loaded.
function loadTitle(t: TFn, filaments: QueueTodoFilament[]): string {
  if (filaments.length > 0 && filaments.every((f) => f.short)) return t('queueTodo.picture.titleReplace');
  if (filaments.length > 1) return t('queueTodo.picture.titleSeveral', { count: filaments.length });
  return t(KIND_TEXT_KEY.load_filament);
}

function EntryRow({ group, entry, onNavigate, onOpenQueue, onStart, startPending, overlayZIndex, headingPrinterId = null }: {
  group: QueueTodoGroup;
  entry: QueueTodoEntry;
  // The printer the group's heading names (`soleModelPrinter`): not named again in the entry.
  headingPrinterId?: number | null;
  onNavigate?: () => void;
  onOpenQueue?: () => void;
  // `printerId`: the printer an "Any <model>" job is started on.
  onStart: (id: number, printerId?: number) => void;
  startPending: boolean;
  overlayZIndex?: string;
}) {
  const { t } = useTranslation();
  const { pathname } = useLocation();
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const Icon = KIND_ICON[entry.kind];

  // Same call and permission as the Plate-is-clear button on the printer card.
  const clearPlate = useMutation({
    mutationFn: () => api.clearPlate(group.printer_id as number),
    onSuccess: () => {
      showToast(t('queue.clearPlateSuccess'));
      queryClient.invalidateQueries({ queryKey: ['printerStatus', group.printer_id] });
      queryClient.invalidateQueries({ queryKey: QUEUE_TODO_KEY });
    },
    onError: (error: unknown) => {
      showToast(error instanceof ApiError && error.message ? error.message : t('queueTodo.actionFailed'), 'error');
      // Refused because the state changed (the plate was cleared elsewhere): read the list again.
      queryClient.invalidateQueries({ queryKey: QUEUE_TODO_KEY });
    },
  });

  // Same call, permission and confirmation as the refill control on the printer card (#3575).
  const [showRefillConfirm, setShowRefillConfirm] = useState(false);
  // The question needs the capacity; without it nothing opens, and nothing is left set to open later.
  const refillOpen = showRefillConfirm && entry.plate_capacity != null;
  useEffect(() => {
    if (showRefillConfirm && entry.plate_capacity == null) setShowRefillConfirm(false);
  }, [showRefillConfirm, entry.plate_capacity]);
  const refillPlates = useMutation({
    mutationFn: () => api.refillPlates(group.printer_id as number),
    onSuccess: (updated) => {
      showToast(t('printers.plateChanger.refilledToast', { capacity: updated.plate_capacity }));
      queryClient.invalidateQueries({ queryKey: ['printers'] });
      queryClient.invalidateQueries({ queryKey: QUEUE_TODO_KEY });
    },
    onError: (error: Error) => {
      showToast(error.message || t('printers.plateChanger.refillFailed'), 'error');
      queryClient.invalidateQueries({ queryKey: QUEUE_TODO_KEY });
    },
  });

  // Same call, permission and confirmation as the Resume of the Queue page (#1818).
  const [showResumeConfirm, setShowResumeConfirm] = useState(false);
  const resumeGate = useMutation({
    mutationFn: () => api.resumeQueueAfterFailure(group.printer_id as number),
    onSuccess: (result) => {
      // The printer's skipped jobs come back too, as on the Queue page: say so.
      showToast(
        result.restored > 0
          ? t('queue.toast.resumedAfterFailure', { restored: result.restored, acknowledged: result.acknowledged })
          : t('queue.toast.resumedModelAfterFailure', { count: result.acknowledged }),
      );
      queryClient.invalidateQueries({ queryKey: ['queue'] });
      queryClient.invalidateQueries({ queryKey: QUEUE_TODO_KEY });
    },
    onError: () => {
      showToast(t('queue.toast.resumeAfterFailureFailed'), 'error');
      queryClient.invalidateQueries({ queryKey: QUEUE_TODO_KEY });
    },
  });
  const resumeGateGate = usePermissionGate()('queue:update_all');

  // Greyed out without the permission, left out when the caller's groups hide
  // what they cannot use (#3639), as the other actions of an entry.
  const clearGate = usePermissionGate()('printers:clear_plate');
  const canClearPlate = clearGate.allowed;
  // Per-job `can_start` comes from the backend (ownership and review rule);
  // the permissions only pick the reason shown on a disabled button.
  // Who may not start waiting jobs (#1620) sees the button greyed out, or not at all when their groups hide what they cannot use (#3639).
  const startGate = usePermissionGate()(['queue:update_all', 'queue:start_unreviewed']);
  const awaitingReview = !startGate.allowed;
  const startBlockedReason = awaitingReview
    ? t('queue.permissions.awaitingReview')
    : t('queue.permissions.noStartPrint');

  const jobs = entry.jobs;
  // A runout's picture: the slots that ran out and what goes into them (#3648).
  const pausedPicture = entry.kind === 'print_paused' && entry.paused?.ams_picture
    ? withColorNames(entry.paused.ams_picture)
    : null;
  // The AMS picture stands in for the slot sentence (#3726).
  const picture = entry.kind === 'load_filament' ? entry.ams_picture ?? null : null;
  const pictures = entry.kind === 'load_filament' ? onePerPrinter(entry.ams_pictures ?? []) : [];
  const hasPicture = picture !== null || pictures.length > 0;
  // The printer of an "Any <model>" entry whose picture is shown: the first
  // one until another is picked. Its picture brings the filaments it misses,
  // which can differ from the entry's (#3726). Once the user works in the
  // picture (a slot menu, the picker, the scanner), the printer shown is
  // kept: a refetch that puts another printer first would otherwise switch
  // the picture and throw away what is open in it.
  const [pickedPrinter, setPickedPrinter] = useState<number | null>(null);
  // Pinned on first use; a pinned printer that left the pictures gives way to the one shown now.
  const keepShown = (printerId: number) =>
    setPickedPrinter((current) => (current !== null && pictures.some((p) => p.printer_id === current) ? current : printerId));
  const shownPicture = pictures.find((p) => p.printer_id === pickedPrinter) ?? pictures[0] ?? null;
  const filaments = shownPicture?.filaments ?? entry.filaments;
  const listedPrinters = entry.kind === 'load_filament' && group.printer_id == null ? entry.printers : [];
  // The title names the printers the entry lists, or the other candidate when that one is shown.
  const modelPrinters = shownPicture && listedPrinters.length > 0 && !listedPrinters.some((p) => p.id === shownPicture.printer_id)
    ? [{ id: shownPicture.printer_id, name: shownPicture.printer_name }]
    : listedPrinters;
  // The heading names this printer already: the title says "Load filament", as for a pinned printer.
  const titlePrinters = modelPrinters.length === 1 && modelPrinters[0].id === headingPrinterId ? [] : modelPrinters;

  // "Print anyway" (#3659) is offered per printer: for the jobs that are held
  // on that printer only because spools are short (`short_only_printer_ids`),
  // and that the caller may start; such a job is started on that printer (an
  // "Any <model>" job is bound to it, a pinned job accepts its own). A job
  // that waits only for short spools but cannot be bound to a printer (one
  // with printer alternatives, #671), or a job of an entry that names no
  // printer, is started without one. The start asks the same "Insufficient
  // filament" question as the queue row.
  // Each button names its job when the entry lists more than one job, also a
  // job started without a printer beside one bound to a printer.
  const anywayJobs = jobs.filter(
    (j) => j.can_start && (!!j.short_only || (j.short_only_printer_ids ?? []).length > 0),
  ).length;
  const anywayButtons = (key: string, offered: typeof jobs, startOn: number | undefined, printerName?: string) => {
    if (entry.kind !== 'load_filament' || offered.length === 0) return null;
    return (
      <div key={key} className="flex flex-wrap gap-2 min-w-0">
        {offered.map((job) => {
          const what = [offered.length > 1 || anywayJobs > 1 || jobs.length > 1 ? job.name : '', printerName ?? ''].filter(Boolean).join(' \u00b7 ');
          const label = what
            ? `${t('queue.filamentShort.printAnyway')}: ${what}`
            : t('queue.filamentShort.printAnyway');
          return (
            <button
              key={job.id}
              type="button"
              data-testid="todo-print-anyway"
              onClick={() => onStart(job.id, startOn)}
              disabled={startPending}
              title={label}
              aria-label={label}
              className="flex items-center gap-1.5 min-w-0 max-w-full px-3 py-1.5 min-h-[36px] text-sm rounded-md bg-amber-500/20 text-amber-400 hover:bg-amber-500/30 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Play className="w-4 h-4 flex-shrink-0" />
              <span className="truncate">{label}</span>
            </button>
          );
        })}
      </div>
    );
  };
  const printAnyway = (printerId: number, printerName?: string) =>
    anywayButtons(
      `printer-${printerId}`,
      jobs.filter((j) => j.can_start && (j.short_only_printer_ids ?? []).includes(printerId)),
      printerId,
      printerName,
    );
  const shownIds = new Set<number>(
    group.printer_id != null
      ? [group.printer_id]
      : pictures.length > 0
        ? pictures.map((p) => p.printer_id)
        : modelPrinters.map((p) => p.id),
  );
  // Also a printer the entry lists but whose picture the pass could not draw
  // (no slot hint): it gets its button by name like one the entry does not show.
  const shortIds = new Set(jobs.flatMap((j) => j.short_only_printer_ids ?? []));
  const elsewhere = [
    ...new Map(
      [
        ...jobs.flatMap((j) => j.short_only_elsewhere ?? []),
        ...(pictures.length > 0 ? entry.printers.filter((p) => shortIds.has(p.id)) : []),
      ]
        .filter((p) => !shownIds.has(p.id))
        .map((p) => [p.id, p]),
    ).values(),
  ];
  // `all`: every job short only, for an entry that names no printer.
  const printAnywayUnbound = (all: boolean) =>
    anywayButtons(
      'unbound',
      jobs.filter((j) => j.can_start && !!j.short_only && (all || (j.short_only_printer_ids ?? []).length === 0)),
      undefined,
    );
  // A load entry of several held jobs lists each with what it misses.
  const jobsWithFilaments = entry.kind === 'load_filament' && jobs.length > 1 && jobs.some((j) => (j.filaments ?? []).length > 0);
  const jobLabel = jobs.length > 2
    ? t('queueTodo.jobCount', { count: jobs.length })
    : jobs.map((j) => j.name).join(', ');

  let action: React.ReactNode = null;
  if (entry.kind === 'plate_clear' && group.printer_id != null) {
    action = !clearGate.render ? null : canClearPlate ? (
      <button
        type="button"
        onClick={() => clearPlate.mutate()}
        disabled={clearPlate.isPending}
        className="flex items-center gap-1.5 px-3 py-1.5 min-h-[36px] text-sm rounded-md bg-bambu-green/20 text-bambu-green hover:bg-bambu-green/30 disabled:opacity-50"
      >
        {clearPlate.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <PlateClearedIcon className="w-4 h-4" />}
        {t('queueTodo.plateIsClear')}
      </button>
    ) : (
      <button
        type="button"
        disabled
        title={t('printers.permission.noControl')}
        className="flex items-center gap-1.5 px-3 py-1.5 min-h-[36px] text-sm rounded-md bg-bambu-dark-tertiary text-bambu-gray opacity-50 cursor-not-allowed"
      >
        <PlateClearedIcon className="w-4 h-4" />
        {t('queueTodo.plateIsClear')}
      </button>
    );
  } else if (entry.kind === 'plate_changer_empty' && group.printer_id != null) {
    action = !clearGate.render ? null : canClearPlate ? (
      <button
        type="button"
        onClick={() => setShowRefillConfirm(true)}
        disabled={refillPlates.isPending}
        title={t('printers.plateChanger.refillTitle', { capacity: entry.plate_capacity })}
        className="flex items-center gap-1.5 px-3 py-1.5 min-h-[36px] text-sm rounded-md bg-bambu-green/20 text-bambu-green hover:bg-bambu-green/30 disabled:opacity-50"
      >
        {refillPlates.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <Layers className="w-4 h-4" />}
        {t('printers.plateChanger.refill')}
      </button>
    ) : (
      <button
        type="button"
        disabled
        title={t('printers.permission.noControl')}
        className="flex items-center gap-1.5 px-3 py-1.5 min-h-[36px] text-sm rounded-md bg-bambu-dark-tertiary text-bambu-gray opacity-50 cursor-not-allowed"
      >
        <Layers className="w-4 h-4" />
        {t('printers.plateChanger.refill')}
      </button>
    );
  } else if (entry.kind === 'previous_failed' && group.printer_id != null) {
    action = !resumeGateGate.render ? null : (
      <button
        type="button"
        onClick={() => setShowResumeConfirm(true)}
        disabled={!resumeGateGate.allowed || resumeGate.isPending}
        title={resumeGateGate.allowed ? t('queue.resumeAfterFailure.button') : t('queue.permissions.noEditItems')}
        className="flex items-center gap-1.5 px-3 py-1.5 min-h-[36px] text-sm rounded-md bg-bambu-green/20 text-bambu-green hover:bg-bambu-green/30 disabled:opacity-50 disabled:cursor-not-allowed"
      >
        {resumeGate.isPending ? <Loader2 className="w-4 h-4 animate-spin" /> : <RotateCcw className="w-4 h-4" />}
        {t('queue.resumeAfterFailure.button')}
      </button>
    );
  } else if (entry.kind === 'start_staged') {
    action = (
      <div className="flex flex-wrap gap-2 min-w-0">
        {jobs.filter((job) => job.can_start || startGate.render).map((job) => {
          const label = jobs.length > 1 ? `${t('queue.actions.startPrint')}: ${job.name}` : t('queue.actions.startPrint');
          return (
            <button
              key={job.id}
              type="button"
              onClick={() => onStart(job.id)}
              disabled={!job.can_start || startPending}
              title={!job.can_start ? startBlockedReason : label}
              aria-label={label}
              className="flex items-center gap-1.5 min-w-0 max-w-full px-3 py-1.5 min-h-[36px] text-sm rounded-md bg-bambu-green/20 text-bambu-green hover:bg-bambu-green/30 disabled:opacity-50 disabled:cursor-not-allowed"
            >
              <Play className="w-4 h-4 flex-shrink-0" />
              <span className="truncate">{label}</span>
            </button>
          );
        })}
      </div>
    );
  } else if (group.printer_id != null && entry.kind !== 'source_trashed') {
    // A job whose file is in the trash is dealt with in the queue (remove it) or the library (restore it).
    action = (
      <Link
        to={`/printers#printer-card-${group.printer_id}`}
        onClick={onNavigate}
        className="text-sm text-bambu-green hover:underline"
      >
        {t('queueTodo.openPrinter')}
      </Link>
    );
  } else if (onOpenQueue) {
    action = (
      <button type="button" onClick={onOpenQueue} className="text-sm text-bambu-green hover:underline">
        {t('queueTodo.openQueue')}
      </button>
    );
  } else if (pathname !== '/queue') {
    action = (
      <Link to="/queue" onClick={onNavigate} className="text-sm text-bambu-green hover:underline">
        {t('queueTodo.openQueue')}
      </Link>
    );
  }

  return (
    // The refill question takes Escape itself; the To do panel stays open under it.
    <li data-testid={`todo-entry-${entry.kind}`} data-todo-modal-open={refillOpen || showResumeConfirm ? 'true' : undefined} className="flex items-start gap-3 py-2">
      <Icon className="w-5 h-5 mt-0.5 flex-shrink-0 text-yellow-500" />
      <div className="flex-1 min-w-0 space-y-1">
        <div className="text-sm text-white break-words">
          {titlePrinters.length > 0 ? (
            <>
              {t('queueTodo.kind.loadFilamentOn')}{' '}
              {titlePrinters.map((p, i) => (
                <span key={p.id}>
                  {i > 0 && ` ${t('queueTodo.or')} `}
                  <Link to={`/printers#printer-card-${p.id}`} onClick={onNavigate} className="text-bambu-green hover:underline">
                    {p.name}
                  </Link>
                </span>
              ))}
            </>
          ) : hasPicture ? (
            loadTitle(t, filaments)
          ) : (
            t(KIND_TEXT_KEY[entry.kind])
          )}
        </div>
        {entry.kind === 'print_paused' && entry.paused && (
          <>
            {pausedProgressLine(entry.paused, t) && (
              <div data-testid="todo-paused-progress" className="text-xs text-bambu-gray-light break-words">
                {pausedProgressLine(entry.paused, t)}
              </div>
            )}
            {pausedCauseText(entry.paused, t) && (
              <div data-testid="todo-paused-cause" className="text-xs text-bambu-gray-light break-words">
                {pausedCauseText(entry.paused, t)}
              </div>
            )}
          </>
        )}
        {pausedPicture && (
          <PictureWithActions picture={pausedPicture} filaments={entry.paused?.filaments ?? []} overlayZIndex={overlayZIndex} />
        )}
        {entry.kind === 'print_paused' && group.printer_id != null && (
          <PausedActions printerId={group.printer_id} printerName={group.printer_name} overlayZIndex={overlayZIndex} />
        )}
        {entry.kind === 'sensor_interlock' && entry.detail && (
          <div className="text-xs text-bambu-gray-light">{entry.detail}</div>
        )}
        {/* "Priority in N h" only with N: an unknown time is not "0 h". */}
        {entry.kind === 'load_filament' && (entry.priority === 'has_priority' || (entry.priority && entry.priority_hours != null)) && (
          <div data-testid="todo-priority" className="text-xs text-bambu-gray-light">
            {entry.priority === 'has_priority'
              ? t('queue.waiting.hasPriority')
              : t('queue.waiting.priorityIn', { hours: entry.priority_hours })}
          </div>
        )}
        {entry.kind === 'load_filament' && (
          <ul className="flex flex-wrap gap-x-3 gap-y-1">
            {filaments.map((f, i) => (
              <li key={i} data-testid="todo-filament" className="flex items-center gap-1.5 min-w-0 max-w-full text-xs text-bambu-gray-light">
                {f.color && (
                  <span
                    data-testid="todo-swatch"
                    role="img"
                    title={f.color_name || f.color}
                    aria-label={f.color_name || f.color}
                    className="inline-block flex-shrink-0 w-3.5 h-3.5 rounded-full border border-white/30"
                    style={{ backgroundColor: f.color }}
                  />
                )}
                {f.short ? (
                  <span data-testid="todo-short" className="min-w-0 break-words">
                    {shortText(t, f, entry.slot_hint?.state === 'replace' ? entry.slot_hint.slots : [], group.printer_model)}
                  </span>
                ) : (
                  <span>{[f.type, f.color_name].filter(Boolean).join(' ')}</span>
                )}
                {(f.nozzle === 0 || f.nozzle === 1) && (
                  <span data-testid="todo-nozzle">
                    ({t(f.nozzle === 1 ? 'printModal.leftNozzleTooltip' : 'printModal.rightNozzleTooltip')})
                  </span>
                )}
                {f.external && (
                  <span data-testid="todo-external">({t('queueTodo.externalSpool')})</span>
                )}
                {f.no_stock && (
                  <span className="text-red-400">({t('queueTodo.noStock')})</span>
                )}
              </li>
            ))}
          </ul>
        )}
        {picture && <PictureWithActions picture={picture} filaments={entry.filaments} overlayZIndex={overlayZIndex} />}
        {pictures.length > 0 && (
          <AmsPictures
            pictures={pictures}
            filaments={entry.filaments}
            selected={shownPicture?.printer_id ?? null}
            onSelect={setPickedPrinter}
            // The title already names the one printer there is.
            nameSingle={
              !(modelPrinters.length === 1 && modelPrinters[0].id === pictures[0].printer_id) &&
              pictures[0].printer_id !== headingPrinterId
            }
            renderPicture={(p, shown) => (
              <div onPointerDownCapture={() => keepShown(p.printer_id)} onFocusCapture={() => keepShown(p.printer_id)}>
                <PictureWithActions picture={p} filaments={shown} overlayZIndex={overlayZIndex} />
              </div>
            )}
            // For the printer shown: none on a printer that lacks a filament.
            renderActions={(p) => printAnyway(p.printer_id)}
          />
        )}
        {entry.kind === 'load_filament' && !hasPicture && <SlotHints entry={entry} printerModel={group.printer_model} />}
        {jobsWithFilaments ? (
          // The held jobs a printer takes together, each with what it misses (#3726).
          <ul data-testid="todo-entry-jobs" className="space-y-0.5">
            {jobs.map((job) => (
              <li key={job.id} data-testid="todo-entry-job" className="flex flex-wrap items-center gap-x-2 gap-y-0.5 min-w-0 text-xs text-bambu-gray">
                <span className="truncate max-w-full" title={job.name}>{job.name}</span>
                {(job.filaments ?? []).map((f, i) => <FilamentChip key={i} filament={f} />)}
              </li>
            ))}
          </ul>
        ) : entry.kind !== 'print_paused' && (
          <div className="text-xs text-bambu-gray truncate max-w-full" title={jobs.map((j) => j.name).join(', ')}>
            {jobLabel}
          </div>
        )}
        {entry.kind === 'load_filament' && entry.more && entry.more.count > 0 && (
          // The printer's other held jobs: what they miss does not fit with this entry. Not a to do of its own.
          <div data-testid="todo-more" className="flex flex-wrap items-center gap-x-2 gap-y-0.5 min-w-0 text-xs text-bambu-gray">
            <span>{t('queueTodo.moreJobs', { count: entry.more.count })}</span>
            {entry.more.filaments.map((f, i) => <FilamentChip key={i} filament={f} />)}
          </div>
        )}
        {/* A missing filament (not a short spool): add a spool, or change the job (#3726). */}
        {entry.kind === 'load_filament' && filaments.some((f) => !f.short) && (
          <>
            {/* The form's filament is the shown printer's: using it pins the picture, as the slots do. */}
            <div
              className="contents"
              onPointerDownCapture={() => shownPicture && keepShown(shownPicture.printer_id)}
              onFocusCapture={() => shownPicture && keepShown(shownPicture.printer_id)}
            >
              <AddSpoolActions filaments={filaments} main={!hasPicture} overlayZIndex={overlayZIndex} />
            </div>
            <JobActions jobs={jobs} canMove={group.printer_id != null} overlayZIndex={overlayZIndex} />
          </>
        )}
        {entry.kind === 'power_on_failed' && group.printer_id != null ? (
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <PowerOnAgain printerId={group.printer_id} />
            {action}
          </div>
        ) : (
          action
        )}
        {/* A job that waits only for a short spool has no Start (#3659). A
            printer's own entry has one button per job; an "Any <model>" entry
            has them under the picture of the printer shown, or, without
            pictures, one per listed printer, named when there are several.
            A job that cannot be bound to a printer has one of its own. */}
        {group.printer_id != null
          ? printAnyway(group.printer_id)
          : pictures.length > 0
            ? null
            : modelPrinters.length > 0
              ? modelPrinters.map((p) => printAnyway(p.id, modelPrinters.length > 1 ? p.name : undefined))
              : printAnywayUnbound(true)}
        {(group.printer_id != null || pictures.length > 0 || modelPrinters.length > 0) && printAnywayUnbound(false)}
        {/* A job listed beside a job its printer is kept for, offered on a
            free printer this entry does not show, named. */}
        {elsewhere.map((p) => printAnyway(p.id, p.name))}
        {entry.kind === 'load_filament' && jobs.some((j) => j.anyway_when_free && !j.can_start) && (
          <p data-testid="todo-anyway-when-free" className="text-xs text-bambu-gray break-words">
            {t('queueTodo.anywayWhenFree', { button: t('queue.filamentShort.printAnyway') })}
          </p>
        )}
      </div>
      {showResumeConfirm && (
        <ConfirmModal
          title={t('queue.resumeAfterFailure.confirmTitle')}
          message={t('queueTodo.resumeGateConfirm', { printer: group.printer_name })}
          confirmText={t('queue.resumeAfterFailure.button')}
          variant="warning"
          overlayZIndex={overlayZIndex}
          onConfirm={() => {
            resumeGate.mutate();
            setShowResumeConfirm(false);
          }}
          onCancel={() => setShowResumeConfirm(false)}
        />
      )}
      {refillOpen && (
        <ConfirmModal
          title={t('printers.plateChanger.refillConfirmTitle')}
          message={t('printers.plateChanger.refillConfirmMessage', { capacity: entry.plate_capacity })}
          confirmText={t('printers.plateChanger.refill')}
          variant="warning"
          overlayZIndex={overlayZIndex}
          onConfirm={() => {
            refillPlates.mutate();
            setShowRefillConfirm(false);
          }}
          onCancel={() => setShowRefillConfirm(false)}
        />
      )}
    </li>
  );
}

// A key per entry of a group that stays with the entry across refetches:
// entries are sorted by kind, so one that appears or goes above (a plate to
// clear when a print ends, a paused print resumed) must not hand its
// position, and with it the open picker, scanner or dialog, to another entry.
// A printer's group has one entry of a kind; an "Any <model>" group can have
// several load entries, told apart by their jobs.
function entryKeys(group: QueueTodoGroup): string[] {
  const seen = new Map<string, number>();
  return group.entries.map((entry) => {
    const firstJob = group.printer_id == null && entry.jobs.length > 0 ? Math.min(...entry.jobs.map((j) => j.id)) : null;
    const base = firstJob == null ? entry.kind : `${entry.kind}-job${firstJob}`;
    const n = seen.get(base) ?? 0;
    seen.set(base, n + 1);
    return n === 0 ? base : `${base}-${n}`;
  });
}

interface QueueTodoListProps {
  todo: QueueTodo | undefined;
  // Closes a surrounding panel when a link is followed.
  onNavigate?: () => void;
  // Queue page: shows the Queue tab. "Open queue" is then a button instead of a link.
  onOpenQueue?: () => void;
  // Lifts the filament confirmations above a surrounding panel.
  overlayZIndex?: string;
  // Shown instead of the list when it has nothing. The list then stays mounted, so what is
  // open in an entry is kept when a refetch empties it; without it the list renders nothing.
  empty?: React.ReactNode;
}

// Everything the queue waits on, grouped by printer. Renders nothing when empty (#3615).
/**
 * The one printer every entry of an "Any <model>" group asks for, if there is
 * one: the heading then names it instead of "Any <model>", as the entries do.
 */
function soleModelPrinter(group: QueueTodoGroup): { id: number; name: string } | null {
  if (group.entries.length === 0) return null;
  let sole: { id: number; name: string } | null = null;
  for (const entry of group.entries) {
    const printers = entry.printers ?? [];
    if (printers.length !== 1) return null;
    if (sole != null && printers[0].id !== sole.id) return null;
    // A picture of another printer (the other candidate), or a job that can be
    // started on another one, makes it about more than one.
    if ((entry.ams_pictures ?? []).some((picture) => picture.printer_id !== printers[0].id)) return null;
    if (entry.jobs.some((job) => (job.short_only_printer_ids ?? []).some((id) => id !== printers[0].id))) return null;
    // A job started without a printer goes wherever the scheduler sends it.
    if (entry.jobs.some((job) => job.short_only && (job.short_only_printer_ids ?? []).length === 0)) return null;
    sole = printers[0];
  }
  return sole;
}

export function QueueTodoList({ todo: latest, onNavigate, onOpenQueue, overlayZIndex, empty }: QueueTodoListProps) {
  const { t } = useTranslation();
  const rootRef = useRef<HTMLDivElement>(null);
  // While something opened from an entry is up in this list, a refetch does not change what it shows.
  const todo = useHeldWhileDialog(latest, rootRef);
  const { startMutation, modals, modalOpen } = useStartQueueItem(overlayZIndex);
  // A group with nothing to show (a printer whose jobs wait on nothing) is
  // left out; the list is empty when no group has an entry or a prepare line.
  const groups = (todo?.groups ?? []).filter((g) => g.entries.length > 0 || prepareLines(g).length > 0);
  // A start question answered after the list emptied is still shown: left
  // set and unseen, it would come up later, unasked, over other entries.
  if (!todo || groups.length === 0) return <>{empty ?? null}{modals}</>;
  return (
    <div ref={rootRef} className="space-y-3 min-w-0" data-testid="queue-todo-list">
      {/* A start question takes Escape itself; the To do panel stays open under it. Out of the layout, so it adds no gap. */}
      <div className="contents" data-todo-modal-open={modalOpen ? 'true' : undefined}>{modals}</div>
      {groups.map((group) => {
        // Not when that printer has a section of its own: two sections would carry its name.
        const solePrinter = group.printer_id == null ? soleModelPrinter(group) : null;
        const sole = solePrinter && !groups.some((g) => g.printer_id === solePrinter.id) ? solePrinter : null;
        return (
        <section
          key={group.printer_id ?? `model-${group.target_model}`}
          className="rounded-lg border border-bambu-dark-tertiary bg-bambu-dark-secondary p-3"
        >
          <h3 className="text-sm font-semibold text-white mb-1 truncate">
            {group.printer_id == null
              ? sole
                ? (
                  <Link to={`/printers#printer-card-${sole.id}`} onClick={onNavigate} className="hover:underline">
                    {sole.name}
                  </Link>
                )
                : t('queueTodo.anyModel', { model: group.target_model ?? group.printer_name })
              : group.printer_name}
          </h3>
          {group.entries.length > 0 && (
            <ul className="divide-y divide-bambu-dark-tertiary">
              {entryKeys(group).map((key, i) => (
                <EntryRow
                  key={key}
                  group={group}
                  entry={group.entries[i]}
                  onNavigate={onNavigate}
                  onOpenQueue={onOpenQueue}
                  onStart={(id, printerId) => startMutation.mutate({ id, printerId })}
                  startPending={startMutation.isPending}
                  overlayZIndex={overlayZIndex}
                  headingPrinterId={sole?.id ?? null}
                />
              ))}
            </ul>
          )}
          {prepareLines(group).length > 0 && <PrepareRows lines={prepareLines(group)} first={group.entries.length === 0} printerModel={group.printer_model} />}
        </section>
        );
      })}
    </div>
  );
}
