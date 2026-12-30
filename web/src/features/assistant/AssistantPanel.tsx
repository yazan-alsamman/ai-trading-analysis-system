import { ArrowUp, Bot, Eraser, FlaskConical, RotateCw, Square, UserRound } from 'lucide-react';
import { useEffect, useId, useRef, useState } from 'react';
import { Badge } from '@/components/ui/Badge';
import { Button, IconButton } from '@/components/ui/Button';
import { Switch } from '@/components/ui/Form';
import { describeContext, PROMPT_GROUPS, SUGGESTED_PROMPTS, type AssistantContext, type QuestionFocus } from '@/domain/assistant';
import { getInstrument } from '@/domain/instruments';
import { tr } from '@/lib/i18n';
import { cn } from '@/lib/cn';
import { userMessage } from '@/services/errors';
import { PlanGate } from '@/features/membership/PlanGate';
import { useFeatureAccess } from '@/features/membership/useFeatureAccess';
import type { AssistantService } from '@/services/types';
import { ReplyCard } from './ReplyCard';
import { useAssistantThread } from './useAssistantThread';

/** A ready question. `prompt` is what is sent when it differs from the label. */
export interface PromptSuggestion {
  label: string;
  prompt?: string;
  focus?: QuestionFocus | null;
}

type Lang = 'ar' | 'en';

/** Wording for the server's language model (the rule-based demo keeps its own English texts). */
const TEXT = {
  ar: {
    title: 'اسأل عن الذهب أو أي إشارة',
    intro: 'مثلاً: إذا وصل السعر إلى مستوى معين، ماذا يمكن أن يحدث؟',
    placeholder: 'اكتب سؤالك…',
    note: 'للتحليل فقط، وليست نصيحة مالية. المحادثة محفوظة في هذا المتصفح.',
    pending: 'يكتب الجواب…',
    failed: 'تعذّر الجواب:',
    retry: 'إعادة المحاولة',
    send: 'إرسال',
    stop: 'إيقاف',
    clear: 'محادثة جديدة',
    suggestions: 'أسئلة مقترحة',
  },
  en: {
    title: 'Ask about gold or any signal',
    intro: 'For example: if price reaches a level, what could happen?',
    placeholder: 'Type your question…',
    note: 'Analysis only, not financial advice. The conversation is kept in this browser.',
    pending: 'Writing the answer…',
    failed: 'The assistant could not answer:',
    retry: 'Retry',
    send: 'Send',
    stop: 'Stop',
    clear: 'New conversation',
    suggestions: 'Suggested questions',
  },
} as const;

const DEFAULT_SUGGESTIONS: Record<Lang, readonly PromptSuggestion[]> = {
  ar: [{ label: 'ما الذي يحرك الذهب اليوم؟' }, { label: 'ما الإشارات المفتوحة الآن؟' }, { label: 'ما أقرب إشارة قد تظهر؟' }],
  en: [{ label: 'What moves gold today?' }, { label: 'Which signals are open now?' }, { label: 'Which signal is closest to appearing?' }],
};

interface Props {
  context: AssistantContext;
  /** Rule-based demo only: the server's model always reads the saved risk profile. */
  shareRisk?: boolean;
  onShareRisk?: (share: boolean) => void;
  /** Language of the panel's own texts with the server's model. Answers follow the question's language. */
  lang?: Lang;
  /** Ready questions for the server's model. */
  suggestions?: readonly PromptSuggestion[];
  /** What typed questions are about, unless a suggestion says otherwise. */
  focus?: QuestionFocus | null;
  /** 'page' for the dedicated view, 'drawer' for the workspace side panel. */
  variant?: 'page' | 'drawer';
  /** A question to send once, e.g. from a "Ask the assistant" link. */
  initialQuestion?: string | null;
  onInitialQuestionSent?: () => void;
  timeZone: string;
  /** Answer with this service instead of the app's (public showcase assistant). */
  service?: AssistantService;
  /** Keep this conversation separately in the browser. */
  storageKey?: string;
  /** Wording of the share-risk switch (the public page shares an example account, not yours). */
  shareLabel?: string;
  shareDescription?: string;
}

export function ContextChips({ context }: { context: AssistantContext }) {
  const items = describeContext(context);
  if (items.length === 0) return <p className="text-xs text-fg-3">No market data is shared. The assistant can only define terms.</p>;
  return (
    <ul aria-label="Data available to the assistant" className="flex flex-wrap gap-1.5">
      {items.map((i) => (
        <li key={i}>
          <Badge tone={i.includes('Model') ? 'forecast' : i.includes('risk') ? 'accent' : 'neutral'}>{i}</Badge>
        </li>
      ))}
    </ul>
  );
}

export function AssistantPanel(props: Props) {
  const access = useFeatureAccess('assistant');
  if (!access.allowed) return <PlanGate feature="assistant" className="h-full justify-center" />;
  return <AssistantPanelBody {...props} />;
}

function AssistantPanelBody({
  context,
  shareRisk = false,
  onShareRisk,
  lang = 'en',
  suggestions,
  focus = null,
  variant = 'page',
  initialQuestion,
  onInitialQuestionSent,
  timeZone,
  service,
  storageKey,
  shareLabel = 'Share my risk profile',
  shareDescription = 'Lets it size trades with your capital and limits.',
}: Props) {
  const thread = useAssistantThread(context, { ...(service ? { service } : {}), ...(storageKey ? { storageKey } : {}) });
  const [draft, setDraft] = useState('');
  const logRef = useRef<HTMLDivElement>(null);
  const inputId = useId();
  // The question last sent from a link, so each one goes out once and the next one still can.
  const sentInitial = useRef<string | null>(null);
  const { send, status } = thread;

  useEffect(() => {
    if (!initialQuestion) {
      sentInitial.current = null;
      return;
    }
    if (sentInitial.current === initialQuestion || status === 'pending') return;
    sentInitial.current = initialQuestion;
    send(initialQuestion, focus);
    onInitialQuestionSent?.();
  }, [initialQuestion, onInitialQuestionSent, send, status, focus]);

  useEffect(() => {
    const el = logRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [thread.messages.length, thread.status]);

  const submit = () => {
    if (!draft.trim()) return;
    if (thread.status === 'pending') return;
    thread.send(draft, focus);
    setDraft('');
  };

  const isDemo = thread.description.provider === 'demo-rules';
  const t = TEXT[lang];
  const ready = suggestions?.length ? suggestions : DEFAULT_SUGGESTIONS[lang];
  const pending = thread.status === 'pending';
  const sendReady = (p: PromptSuggestion) => thread.send(p.prompt ?? p.label, p.focus ?? focus);
  const lastReply = [...thread.messages].reverse().find((m) => m.role === 'assistant');
  const lastReplyId = lastReply?.id;
  // The latest answer offers its own next steps; the generic chips are for answers without a kind.
  const showChips = isDemo && thread.messages.length > 0 && thread.status !== 'pending' && !lastReply?.kind;
  const where = context.symbol && context.timeframe ? `${getInstrument(context.symbol).display} ${context.timeframe}` : null;

  return (
    <div dir={!isDemo && lang === 'ar' ? 'rtl' : 'ltr'} className="flex h-full min-h-0 flex-col">
      {/* What the assistant is, and what it can see */}
      {isDemo ? (
      <div className="flex shrink-0 flex-col gap-3 border-b border-line px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={isDemo ? 'demo' : 'forecast'}>
            {isDemo ? <FlaskConical aria-hidden className="size-3" /> : <Bot aria-hidden className="size-3" />}
            {thread.description.label}
          </Badge>
          <p className="hidden min-w-0 flex-1 text-xs text-fg-3 sm:block">{thread.description.description}</p>
          <span className="flex-1 sm:hidden" />
          {thread.messages.length > 0 && <IconButton icon={Eraser} size="sm" label="Clear conversation" onClick={thread.clear} tooltipSide="left" />}
        </div>
        <div className="flex flex-col gap-2">
          <p className="eyebrow">Context{where ? ` · ${where}` : ''}</p>
          <ContextChips context={context} />
          <Switch checked={shareRisk} onChange={(v) => onShareRisk?.(v)} label={shareLabel} description={shareDescription} />
        </div>
      </div>
      ) : (
        thread.messages.length > 0 && (
          <div className="flex shrink-0 justify-end border-b border-line px-3 py-1.5">
            <Button size="sm" variant="ghost" icon={Eraser} onClick={thread.clear}>
              {t.clear}
            </Button>
          </div>
        )
      )}

      {/* Conversation */}
      <div ref={logRef} role="log" aria-live="polite" aria-label="Conversation" tabIndex={0} className="min-h-0 flex-1 overflow-y-auto px-4 py-4">
        {thread.messages.length === 0 && !isDemo ? (
          <div className="flex flex-col gap-4">
            <div>
              <p className="text-lg font-semibold text-fg">{t.title}</p>
              <p className="mt-1 text-sm text-fg-2">{t.intro}</p>
            </div>
            <ul aria-label={t.suggestions} className={cn('grid gap-2', variant === 'page' && 'sm:grid-cols-2')}>
              {ready.map((p) => (
                <li key={p.label}>
                  <button
                    type="button"
                    onClick={() => sendReady(p)}
                    className="h-full w-full rounded-lg border border-line bg-inset px-3 py-2.5 text-start text-sm text-fg-2 transition-colors hover:border-forecast/50 hover:bg-hover hover:text-fg"
                  >
                    {p.label}
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ) : thread.messages.length === 0 ? (
          <div className="flex flex-col gap-4">
            <div>
              <p className={cn('display text-fg', variant === 'page' ? 'text-d3' : 'text-xl')}>
                Question the evidence, <em>not the market.</em>
              </p>
              <p className="mt-2 max-w-xl text-sm text-fg-2">
                Answers are built only from the context above. Ask what the model saw, what would prove it wrong, or what a trade means for your capital.
              </p>
            </div>
            <div className={cn('grid gap-4', variant === 'page' && 'sm:grid-cols-2')}>
              {PROMPT_GROUPS.map((g) => (
                <section key={g.title} aria-label={g.title}>
                  <p className="eyebrow mb-2">{g.title}</p>
                  <ul className="flex flex-col gap-2">
                    {g.prompts.map((p) => (
                      <li key={p}>
                        <button
                          type="button"
                          onClick={() => thread.send(p)}
                          className="group flex w-full items-center justify-between gap-3 rounded-lg border border-line bg-inset px-3 py-2.5 text-left text-sm text-fg-2 transition-colors hover:border-forecast/50 hover:bg-hover hover:text-fg"
                        >
                          {p}
                          <ArrowUp aria-hidden className="size-3.5 shrink-0 rotate-45 text-fg-3 transition-transform group-hover:translate-x-0.5 group-hover:text-forecast" />
                        </button>
                      </li>
                    ))}
                  </ul>
                </section>
              ))}
            </div>
          </div>
        ) : (
          <ol className="flex flex-col gap-5">
            {thread.messages.map((m) => (
              <li key={m.id} className={cn('flex gap-3', m.role === 'user' && 'flex-row-reverse')}>
                <span
                  aria-hidden
                  className={cn(
                    'mt-0.5 inline-flex size-7 shrink-0 items-center justify-center rounded-full border',
                    m.role === 'user' ? 'border-line-strong bg-raised text-fg-2' : 'border-forecast/40 bg-forecast-soft text-forecast',
                  )}
                >
                  {m.role === 'user' ? <UserRound className="size-3.5" /> : <Bot className="size-3.5" />}
                </span>
                <div className={cn('min-w-0', m.role === 'user' ? 'max-w-[85%]' : 'flex-1')}>
                  <p className="sr-only">{m.role === 'user' ? 'You said' : 'Assistant replied'}</p>
                  {m.role === 'user' ? (
                    <p dir="auto" className="rounded-2xl rounded-se-sm bg-selected px-3.5 py-2 text-sm text-fg">{m.content}</p>
                  ) : (
                    <ReplyCard message={m} lang={isDemo ? 'en' : lang} timeZone={timeZone} onFollowUp={(p) => thread.send(p)} followUpsEnabled={thread.status !== 'pending' && m.id === lastReplyId} />
                  )}
                </div>
              </li>
            ))}
            {thread.status === 'pending' && (
              <li className="flex items-center gap-3 text-sm text-fg-3" role="status">
                <span aria-hidden className="inline-flex size-7 items-center justify-center rounded-full border border-forecast/40 bg-forecast-soft text-forecast">
                  <Bot className="size-3.5" />
                </span>
                <span className="inline-flex gap-1" aria-hidden>
                  {[0, 1, 2].map((i) => (
                    <span key={i} className="size-1.5 animate-pulse rounded-full bg-fg-3" style={{ animationDelay: `${i * 150}ms` }} />
                  ))}
                </span>
                <span>{isDemo ? 'Composing an answer from the context…' : t.pending}</span>
              </li>
            )}
          </ol>
        )}
        {thread.status === 'error' && (
          <div role="alert" className="mt-4 flex flex-wrap items-center gap-3 rounded-lg border border-danger/40 bg-danger-soft px-3 py-2 text-sm text-fg">
            <span className="flex-1">{isDemo ? TEXT.en.failed : t.failed} {userMessage(thread.error)}</span>
            <Button size="sm" icon={RotateCw} onClick={thread.retry}>
              {isDemo ? TEXT.en.retry : t.retry}
            </Button>
          </div>
        )}
      </div>

      {/* Composer */}
      <form
        className="shrink-0 border-t border-line p-3"
        onSubmit={(e) => {
          e.preventDefault();
          submit();
        }}
      >
        {showChips && (
          <ul aria-label="Suggested questions" className="-mx-1 mb-2 flex gap-1.5 overflow-x-auto px-1 pb-1">
            {SUGGESTED_PROMPTS.map((p) => (
              <li key={p} className="shrink-0">
                <button
                  type="button"
                  onClick={() => thread.send(p)}
                  className="h-7 rounded-full border border-line px-3 text-xs whitespace-nowrap text-fg-2 hover:border-line-strong hover:bg-hover hover:text-fg"
                >
                  {p}
                </button>
              </li>
            ))}
          </ul>
        )}
        {!isDemo && thread.messages.length > 0 && !pending && (
          <ul aria-label={t.suggestions} className="-mx-1 mb-2 flex gap-1.5 overflow-x-auto px-1 pb-1">
            {ready.map((p) => (
              <li key={p.label} className="shrink-0">
                <button
                  type="button"
                  onClick={() => sendReady(p)}
                  className="h-8 rounded-full border border-line px-3 text-xs whitespace-nowrap text-fg-2 hover:border-line-strong hover:bg-hover hover:text-fg"
                >
                  {p.label}
                </button>
              </li>
            ))}
          </ul>
        )}
        <label htmlFor={inputId} className="sr-only">
          {tr('Ask the assistant')}
        </label>
        <div className="flex items-end gap-2 rounded-xl border border-line-strong bg-inset p-1.5 focus-within:border-accent">
          <textarea
            id={inputId}
            rows={1}
            dir={draft || isDemo ? 'auto' : undefined}
            value={draft}
            maxLength={1000}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey) {
                e.preventDefault();
                submit();
              }
            }}
            placeholder={!isDemo ? t.placeholder : where ? `Ask about ${where}…` : 'Ask about an analysis, a term or your risk…'}
            className="max-h-32 min-h-9 flex-1 resize-none bg-transparent px-2 py-2 text-sm text-fg placeholder:text-fg-3 focus:outline-none"
          />
          {thread.status === 'pending' ? (
            <Button size="md" shape="pill" icon={Square} onClick={thread.cancel} aria-label="Stop the answer">
              {isDemo ? TEXT.en.stop : t.stop}
            </Button>
          ) : (
            <Button type="submit" size="md" shape="pill" variant="primary" icon={ArrowUp} disabled={!draft.trim()} aria-label="Send question">
              {isDemo ? TEXT.en.send : t.send}
            </Button>
          )}
        </div>
        <p className="mt-1.5 px-1 text-xs text-fg-3">
          {isDemo ? 'Analysis support only — never financial advice, and it cannot place trades. History is kept in this browser.' : t.note}
        </p>
      </form>
    </div>
  );
}
