import { createElement, Fragment, useEffect, useState, useSyncExternalStore, type ReactNode } from 'react';
import { z } from 'zod';
import { config } from '@/services/config';
import { readStored, writeStored } from './storage';

export type UiLang = 'ar' | 'en';

const KEY = 'ata.signals.lang.v1';
const read = () => readStored(KEY, z.enum(['ar', 'en']), 'ar');

let current: UiLang | null = null;
/** English text → Arabic. Loaded with the app, so the public pages do not carry it. */
let arabic: Record<string, string> = {};
let arabicLoaded = false;
/** The public pages and sign-in are English: only text inside the app's shell is translated. */
let inShell = false;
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

/** The language of the signed-in pages: the demo is English only. */
export const activeLang = (): UiLang => (config.dataSource === 'api' ? snapshot() : 'en');

/** True once the current language can be shown. */
export function useTranslationsReady(): boolean {
  useUiLang();
  inShell = true;
  useEffect(() => {
    inShell = true;
    return () => {
      inShell = false;
    };
  }, []);
  const needed = activeLang() === 'ar' && !arabicLoaded;
  const [, setLoaded] = useState(false);
  useEffect(() => {
    if (!needed) return;
    let live = true;
    const done = () => {
      arabicLoaded = true;
      if (live) setLoaded(true);
    };
    import('./ar')
      .then((m) => {
        arabic = m.AR;
      }, () => undefined) // Could not be fetched: English text is better than no page.
      .then(done);
    return () => {
      live = false;
    };
  }, [needed]);
  return !needed;
}

/** The language text is being shown in at this moment: English outside the app's shell. */
export const shownLang = (): UiLang => (inShell ? activeLang() : 'en');

const lookup = (text: string) => (shownLang() === 'ar' ? (arabic[text] ?? text) : text);

/**
 * Text in the site's language, by its English wording; `{0}`, `{1}`… are filled from `values`.
 * Not reactive by itself: the shell mounts the page again when the language changes.
 */
export function tr(text: string, values?: readonly unknown[]): string {
  const out = lookup(text);
  return values ? out.replace(/\{(\d)\}/g, (_, i: string) => {
    const v = values[Number(i)];
    return v === null || v === undefined || typeof v === 'boolean' ? '' : String(v);
  }) : out;
}

/** Like `tr`, when some of the values are elements. */
export function trx(text: string, values: readonly ReactNode[]): ReactNode {
  return lookup(text)
    .split(/(\{\d\})/)
    .map((part, i) => createElement(Fragment, { key: i }, /^\{\d\}$/.test(part) ? values[Number(part[1])] : part));
}

/** Translates a node when it is plain text, for shared components that receive labels from constants. */
export const trNode = (node: ReactNode): ReactNode => (typeof node === 'string' ? tr(node) : node);
