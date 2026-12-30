import { useCallback, useState } from 'react';
import { z } from 'zod';
import { readStored, writeStored } from '@/lib/storage';
import type { UiLang } from './apexText';

const KEY = 'ata.signals.lang.v1';

/** Language of the signals pages and their assistant, remembered in this browser (Arabic until changed). */
export function useUiLang(): [UiLang, (lang: UiLang) => void] {
  const [lang, setLang] = useState<UiLang>(() => readStored(KEY, z.enum(['ar', 'en']), 'ar'));
  const change = useCallback((next: UiLang) => {
    setLang(next);
    writeStored(KEY, next);
  }, []);
  return [lang, change];
}
