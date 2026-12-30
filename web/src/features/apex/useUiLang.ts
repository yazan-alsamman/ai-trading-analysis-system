import { useSyncExternalStore } from 'react';
import { z } from 'zod';
import { readStored, writeStored } from '@/lib/storage';
import type { UiLang } from './apexText';

const KEY = 'ata.signals.lang.v1';
const read = () => readStored(KEY, z.enum(['ar', 'en']), 'ar');

let current: UiLang | null = null;
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
  // Another tab changed it.
  const onStorage = (e: StorageEvent) => {
    if (e.key !== KEY) return;
    current = read();
    listener();
  };
  listeners.add(listener);
  window.addEventListener('storage', onStorage);
  return () => {
    listeners.delete(listener);
    window.removeEventListener('storage', onStorage);
  };
}

const snapshot = () => (current ??= read());

function setUiLang(next: UiLang) {
  current = next;
  writeStored(KEY, next);
  listeners.forEach((l) => l());
}

/** The site's language, one choice for every page, remembered in this browser (Arabic until changed). */
export function useUiLang(): [UiLang, (lang: UiLang) => void] {
  return [useSyncExternalStore(subscribe, snapshot, () => 'ar'), setUiLang];
}
