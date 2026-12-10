/** Every literal t('…') key used by the To do components exists in every locale. */
import { it, expect } from 'vitest';
import { readFileSync } from 'fs';
import { resolve } from 'path';
import en from '../../i18n/locales/en';
import de from '../../i18n/locales/de';
import ru from '../../i18n/locales/ru';
import ja from '../../i18n/locales/ja';

const files = ['QueueTodoList', 'QueueTodoLauncher', 'QueueTodoEntryActions', 'QueueTodoSlotActions', 'QueueTodoAmsPicture', 'QueueTodoPausedActions', 'AssignSpoolPicker', 'MaterialMismatchConfirm']
  .map((f) => resolve(__dirname, '../../components', `${f}.tsx`))
  .concat([resolve(__dirname, '../../hooks/useStartQueueItem.tsx')]);

function has(obj: Record<string, unknown>, key: string): boolean {
  const parts = key.split('.');
  let cur: unknown = obj;
  for (let i = 0; i < parts.length; i++) {
    if (typeof cur !== 'object' || cur === null) return false;
    const rec = cur as Record<string, unknown>;
    const last = i === parts.length - 1;
    if (last) return parts[i] in rec || `${parts[i]}_one` in rec || `${parts[i]}_other` in rec;
    cur = rec[parts[i]];
  }
  return false;
}

it('all literal keys exist', () => {
  const missing: string[] = [];
  for (const f of files) {
    const src = readFileSync(f, 'utf8');
    for (const m of src.matchAll(/\bt\(\s*'([a-zA-Z0-9_.]+)'/g)) {
      for (const [name, loc] of [['en', en], ['de', de], ['ru', ru], ['ja', ja]] as const) {
        if (!has(loc as Record<string, unknown>, m[1])) missing.push(`${name}:${m[1]}`);
      }
    }
  }
  expect([...new Set(missing)]).toEqual([]);
});
