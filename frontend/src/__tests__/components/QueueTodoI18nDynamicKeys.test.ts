/** Template keys the To do list builds at run time exist (check:i18n keeps the other locales in step). */
import { it, expect } from 'vitest';
import en from '../../i18n/locales/en';

const get = (key: string) => key.split('.').reduce<unknown>((o, p) => (o && typeof o === 'object' ? (o as Record<string, unknown>)[p] ?? (o as Record<string, unknown>)[`${p}_one`] : undefined), en);

it('dynamic keys exist', () => {
  const keys = [
    ...['has', 'have'].flatMap((v) => [`queueTodo.short.${v}Grams`, `queueTodo.short.${v}GramsNeeds`]),
    'queueTodo.short.plain', 'queueTodo.short.in',
    ...['free', 'replaceable', 'replace', 'allNeeded', 'labelled', 'unknownJobs', 'withGrams', 'more', 'less'].map((k) => `queueTodo.slotHint.${k}`),
    ...['printPaused', 'plateClear', 'plateChangerEmpty', 'sourceTrashed', 'loadFilament', 'startStaged', 'sensorInterlock', 'powerOnFailed', 'loadFilamentOn'].map((k) => `queueTodo.kind.${k}`),
    'queueTodo.picture.titleReplace', 'queueTodo.picture.titleSeveral',
    'queue.waiting.filament', 'queue.waiting.noMatch', 'queue.waiting.priorityIn', 'queue.waiting.hasPriority', 'queue.waiting.sourceTrashed',
  ];
  expect(keys.filter((k) => typeof get(k) !== 'string')).toEqual([]);
});
