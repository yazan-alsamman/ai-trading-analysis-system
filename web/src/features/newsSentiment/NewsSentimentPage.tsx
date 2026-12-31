import { Newspaper, RotateCcw, ScanText } from 'lucide-react';
import { useState } from 'react';
import { useServices } from '@/app/contexts';
import { Badge, type BadgeTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Field, FormError, Textarea } from '@/components/ui/Form';
import { Page, PageHeader, Panel } from '@/components/ui/Panel';
import { EmptyState } from '@/components/ui/StateViews';
import { HEADLINE_MAX_CHARS, type ClassifiedHeadline, type HeadlineLabel } from '@/domain/aiInsights';
import { tr } from '@/lib/i18n';
import { usePageTitle } from '@/hooks/usePageTitle';
import { isApiError, userMessage } from '@/services/errors';

const LABEL: Record<HeadlineLabel, { text: string; ar: string; tone: BadgeTone; meaning: string }> = {
  positive: { text: 'Positive for gold', ar: 'إيجابي للذهب', tone: 'up', meaning: 'The headline reads as supportive of the gold price.' },
  negative: { text: 'Negative for gold', ar: 'سلبي للذهب', tone: 'down', meaning: 'The headline reads as a headwind for the gold price.' },
  neutral: { text: 'Neutral for gold', ar: 'محايد للذهب', tone: 'neutral', meaning: 'The headline carries no clear push either way for gold.' },
};

const EXAMPLES = [
  'Gold rises as dollar weakens after soft US jobs data',
  'Gold falls to two-week low as Treasury yields climb',
  'Gold steady ahead of Fed decision',
];

const HISTORY = 8;

/** A 503 means the classifier is switched off on the server or its model is not loaded. */
function classifyError(e: unknown): string {
  if (isApiError(e) && e.status === 503) return tr('The news classifier is not available on the server right now. Try again later.');
  return userMessage(e);
}

interface Tried extends ClassifiedHeadline {
  id: number;
  model: string;
}

/**
 * Try the platform's news model: type a headline, get its sentiment toward
 * gold from the F2 FinBERT classifier (docs/news-nlp.md). Only the label is
 * shown: the model's probabilities are overconfident. Nothing is stored.
 */
export function NewsSentimentPage() {
  usePageTitle(tr('News sentiment'));
  const services = useServices();
  const [text, setText] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tried, setTried] = useState<Tried[]>([]);
  const latest = tried[0] ?? null;
  const trimmed = text.trim();
  const tooLong = trimmed.length > HEADLINE_MAX_CHARS;

  const classify = async (headline: string) => {
    const h = headline.trim();
    if (!h || h.length > HEADLINE_MAX_CHARS) return;
    setBusy(true);
    setError(null);
    try {
      const res = await services.aiInsights.classifyHeadlines([h]);
      const r = res.results[0];
      if (r) setTried((prev) => [{ ...r, model: res.model, id: Date.now() }, ...prev].slice(0, HISTORY));
    } catch (e) {
      setError(classifyError(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Page>
      <PageHeader
        eyebrow={tr('Research · AI')}
        title={tr('News sentiment')}
        description={tr('Type a news headline and the platform’s news model tells you whether it reads as positive, negative or neutral for gold. Educational information, not financial advice: a headline’s tone is not a price forecast.')}
      />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
        <Panel title={tr('Try a headline')} meta={<span>{tr('English headlines work best')}</span>}>
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              void classify(text);
            }}
          >
            <Field
              label={tr('Headline')}
              hint={tr('One headline, up to {0} characters. It is not stored.', [HEADLINE_MAX_CHARS])}
              error={tooLong ? tr('Keep it under {0} characters.', [HEADLINE_MAX_CHARS]) : undefined}
            >
              {({ id, describedBy, invalid }) => (
                <Textarea
                  id={id}
                  rows={4}
                  value={text}
                  invalid={invalid}
                  aria-describedby={describedBy}
                  placeholder={tr('e.g. Gold climbs as inflation fears boost hedging demand')}
                  onChange={(e) => setText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
                      e.preventDefault();
                      void classify(text);
                    }
                  }}
                />
              )}
            </Field>
            <FormError message={error} />
            <div className="flex flex-wrap items-center gap-2">
              <Button type="submit" variant="primary" icon={ScanText} loading={busy} disabled={!trimmed || tooLong || busy}>{tr('Classify headline')}</Button>
              {text && (
                <Button type="button" variant="ghost" icon={RotateCcw} onClick={() => setText('')} disabled={busy}>{tr('Clear')}</Button>
              )}
            </div>
            <div className="flex flex-col gap-1.5 border-t border-line pt-3">
              <span className="text-xs text-fg-3">{tr('Or try an example:')}</span>
              <div className="flex flex-wrap gap-1.5">
                {EXAMPLES.map((ex) => (
                  <button
                    key={ex}
                    type="button"
                    disabled={busy}
                    className="rounded border border-line px-2 py-0.5 text-start text-xs text-fg-2 hover:bg-hover disabled:opacity-50"
                    onClick={() => {
                      setText(ex);
                      void classify(ex);
                    }}
                  >
                    {ex}
                  </button>
                ))}
              </div>
            </div>
          </form>
        </Panel>

        <Panel title={tr('Result')} meta={latest ? <span>{tr('model {0}', [latest.model])}</span> : undefined}>
          {latest ? (
            <div className="flex flex-col gap-4" aria-live="polite">
              <ResultView r={latest} />
              {tried.length > 1 && (
                <div className="flex flex-col gap-2 border-t border-line pt-3">
                  <span className="text-xs text-fg-3">{tr('Earlier in this session')}</span>
                  <ul className="flex flex-col gap-1.5">
                    {tried.slice(1).map((t) => (
                      <li key={t.id} className="flex min-w-0 items-center gap-2 text-sm">
                        <Badge tone={LABEL[t.label].tone} className="w-36 justify-center">
                          {tr(LABEL[t.label].text)}
                        </Badge>
                        <span dir="auto" className="min-w-0 truncate text-fg-2" title={t.text}>
                          {t.text}
                        </span>
                      </li>
                    ))}
                  </ul>
                </div>
              )}
            </div>
          ) : (
            <EmptyState icon={Newspaper} title={tr('No headline yet')} description={tr('Type a headline or pick an example to see how the model reads it for gold.')} compact />
          )}
        </Panel>
      </div>
      <p className="text-xs text-fg-3">{tr('The model is FinBERT fine-tuned on gold-market headlines (finbert-gold-v1). On headlines it had never seen it labelled about 9 in 10 the same way as a human. It judges the wording of one headline only: it does not know the price, the time, or other news. Only the label is shown, because the model’s own confidence numbers are not reliable enough to display.')}</p>
    </Page>
  );
}

function ResultView({ r }: { r: Tried }) {
  const l = LABEL[r.label];
  return (
    <div className="flex flex-col gap-3">
      <p dir="auto" className="text-sm text-fg">
        “{r.text}”
      </p>
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone={l.tone} className="h-7 px-2.5 text-sm">
          {tr(l.text)}
        </Badge>
        {tr(l.text) !== l.ar && (
          <span dir="rtl" className="text-sm text-fg-2">
            {l.ar}
          </span>
        )}
      </div>
      <p className="text-xs text-fg-3">{tr(l.meaning)}</p>
    </div>
  );
}
