import { X } from 'lucide-react';
import { useCallback, useMemo } from 'react';
import { useSearchParams } from 'react-router';
import { usePreferences, useServices } from '@/app/contexts';
import { IconButton } from '@/components/ui/Button';
import { PageHeader } from '@/components/ui/Panel';
import { EMPTY_CONTEXT, type QuestionFocus } from '@/domain/assistant';
import { isInstrumentSymbol, type InstrumentSymbol } from '@/domain/instruments';
import { strategyTitle } from '@/features/apex/apexText';
import { LanguageSwitch } from '@/features/apex/apexUi';
import { useUiLang } from '@/features/apex/useUiLang';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { AssistantPanel, type PromptSuggestion } from './AssistantPanel';

/** The chat with the server's language model. A link can bring a question, a signal and a price. */
export function LiveAssistantPage() {
  usePageTitle('Assistant');
  const services = useServices();
  const { timeZone } = usePreferences();
  const [params, setParams] = useSearchParams();
  const [lang, setLang] = useUiLang();
  const ar = lang === 'ar';
  const setupId = params.get('apex_setup_id');
  const price = Number(params.get('what_if_price'));
  const sym = params.get('symbol') ?? '';
  const symbol: InstrumentSymbol = isInstrumentSymbol(sym) ? sym : 'XAUUSD';

  const suggestions = useResource(`apex:chat:suggestions:${lang}`, (signal) => services.apex.chatSuggestions({ symbol: 'XAUUSD', language: lang }, { signal }));
  const setup = useResource(`assistant:setup:${setupId ?? ''}`, (signal) => (setupId ? services.apex.setup(setupId, { signal }) : Promise.resolve(null)));

  const focus = useMemo<QuestionFocus | null>(() => {
    const f: QuestionFocus = { ...(setupId ? { apexSetupId: setupId } : {}), ...(Number.isFinite(price) && price > 0 ? { whatIfPrice: price } : {}) };
    return Object.keys(f).length ? f : null;
  }, [setupId, price]);
  const ready = useMemo<PromptSuggestion[]>(
    () =>
      (suggestions.data?.suggestions ?? []).map((s) => ({
        label: s.label,
        prompt: s.prompt,
        focus: { ...(s.apex_setup_id ? { apexSetupId: s.apex_setup_id } : {}), ...(s.what_if_price ? { whatIfPrice: s.what_if_price } : {}) },
      })),
    [suggestions.data],
  );

  const drop = useCallback(
    (...keys: string[]) =>
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          keys.forEach((k) => next.delete(k));
          return next;
        },
        { replace: true },
      ),
    [setParams],
  );
  // The price belongs to the linked question only; the signal stays until the user removes it.
  const questionSent = useCallback(() => drop('q', 'what_if_price'), [drop]);

  return (
    <div className="mx-auto flex min-h-0 w-full max-w-4xl flex-1 flex-col gap-4 px-4 py-5 sm:px-6">
      <div dir={ar ? 'rtl' : 'ltr'} className="flex flex-col gap-3">
        <PageHeader title={ar ? 'المساعد' : 'Assistant'} actions={<LanguageSwitch lang={lang} onChange={setLang} />} />
        {setup.data && (
          <p className="flex items-center gap-2 text-sm text-fg-2">
            {ar ? 'السؤال عن:' : 'Asking about:'}
            <span className="font-medium text-fg">
              {setup.data.symbol} · {strategyTitle(setup.data.pillar, lang)}
            </span>
            <IconButton icon={X} size="sm" label={ar ? 'إزالة الإشارة من السؤال' : 'Stop asking about this signal'} onClick={() => drop('apex_setup_id')} />
          </p>
        )}
      </div>
      <section aria-label="Conversation with the assistant" className="min-h-[420px] flex-1 basis-0 overflow-hidden rounded-xl border border-line bg-surface">
        <AssistantPanel
          context={{ ...EMPTY_CONTEXT, symbol }}
          lang={lang}
          suggestions={ready}
          focus={focus}
          initialQuestion={params.get('q')}
          onInitialQuestionSent={questionSent}
          timeZone={timeZone}
        />
      </section>
    </div>
  );
}
