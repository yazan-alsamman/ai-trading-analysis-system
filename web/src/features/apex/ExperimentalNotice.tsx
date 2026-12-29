import { FlaskConical } from 'lucide-react';

const TEXT = {
  ar: 'إشارات تجريبية: المحرك لسا قيد الاختبار على حساب ديمو. لا تدل النتائج السابقة على النتائج المستقبلية.',
  en: 'Experimental signals: the engine is still being tested on a demo account. Past results do not predict future results.',
};

/** Always visible on the APEX page, above every tab. */
export function ExperimentalNotice({ lang }: { lang: 'ar' | 'en' }) {
  return (
    <div
      role="note"
      className="flex items-start gap-2 rounded-lg border border-warning/40 bg-warning-soft px-3 py-2 text-sm text-fg"
    >
      <FlaskConical aria-hidden className="mt-0.5 size-4 shrink-0 text-warning" />
      <p>{TEXT[lang]}</p>
    </div>
  );
}
