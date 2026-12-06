/**
 * The To do list's counted strings have the few/many forms Russian, Polish and
 * Ukrainian need; without them i18next fell back to English for 2-4 and 5+.
 */
import { describe, it, expect } from 'vitest';
import i18n from 'i18next';
import ru from '../../i18n/locales/ru';
import pl from '../../i18n/locales/pl';
import uk from '../../i18n/locales/uk';
import en from '../../i18n/locales/en';

async function instance(lng: string, resources: Record<string, unknown>) {
  const inst = i18n.createInstance();
  await inst.init({ lng, fallbackLng: 'en', resources: { [lng]: { translation: resources }, en: { translation: en } } });
  return inst;
}

const KEYS = ['queueTodo.jobCount', 'queueTodo.moreJobs', 'queueTodo.picture.titleSeveral', 'queueTodo.picture.inStock'];

describe('counted To do strings in ru, pl and uk', () => {
  for (const [lng, res] of [['ru', ru], ['pl', pl], ['uk', uk]] as const) {
    it(`${lng}: 1, 3 and 5 are translated, 5 differs from 3`, async () => {
      const t = (await instance(lng, res as Record<string, unknown>)).t;
      const english = (await instance('en', en as Record<string, unknown>)).t;
      for (const key of KEYS) {
        for (const count of [1, 3, 5, 22]) {
          expect(t(key, { count }), `${key} ${count}`).not.toBe(english(key, { count }));
        }
        expect(t(key, { count: 5 })).not.toBe(t(key, { count: 3 }).replace('3', '5'));
      }
    });
  }
});
