import { useTranslation } from 'react-i18next';
import { ConfirmModal } from './ConfirmModal';
import { materialMismatchMessage, type MaterialMismatch } from '../utils/assignMismatch';

/**
 * The question asked before a spool goes into a slot of another material, as
 * the Assign Spool dialog and the QR assignment ask it. A To do entry also
 * asks it for a spool of another colour than the job needs (`colorNote`).
 */
export function MaterialMismatchConfirm({
  mismatch,
  colorNote,
  location,
  isLoading,
  onConfirm,
  onCancel,
}: {
  /** The material that does not match; null when only the colour does not. */
  mismatch: MaterialMismatch | null;
  /** Why the colour does not match the filament the slot is for. */
  colorNote?: string;
  /** The slot, as the question names it. */
  location: string;
  isLoading?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const { t } = useTranslation();
  const body = mismatch ? materialMismatchMessage(t, mismatch, location) : t('inventory.assignReconfigureNote');
  return (
    <ConfirmModal
      title={mismatch ? t('inventory.assignMismatchTitle') : t('queueTodo.assign.colorMismatchTitle')}
      message={colorNote ? `${colorNote}\n\n${body}` : body}
      confirmText={t('inventory.assignMismatchConfirm')}
      variant="warning"
      // Above the assign dialogs' own z-[100] layer (#1336) — without this the
      // question is hidden behind the dialog that asks it.
      overlayZIndex="z-[110]"
      isLoading={isLoading}
      onConfirm={onConfirm}
      onCancel={onCancel}
    />
  );
}
