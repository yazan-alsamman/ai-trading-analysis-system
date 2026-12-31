import { ImageUp, ShieldAlert, Upload } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { usePreferences, useServices } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Field, FormError, Input, Select } from '@/components/ui/Form';
import { Page, PageHeader, Panel, Stat } from '@/components/ui/Panel';
import { EmptyState, Loading, SkeletonRows } from '@/components/ui/StateViews';
import type { ChartAnalysis, DailyQuota } from '@/domain/aiInsights';
import { tr } from '@/lib/i18n';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { formatDateTime, formatNumber, formatPercent } from '@/lib/format';
import { isApiError, userMessage } from '@/services/errors';
import { ChartAnnotations } from './ChartAnnotations';
import { TriadChartReading } from './TriadChartReading';

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp'];

/** A 503 from a Gemini feature means the server has it switched off or the model is busy. */
function aiErrorMessage(e: unknown): string {
  if (isApiError(e) && e.status === 503) return tr('This AI feature is not available on the server right now (switched off or busy). Try again later.');
  if (isApiError(e) && e.kind === 'rate_limited') return tr('You have used today’s quota for this feature. It resets at 00:00 UTC.');
  return userMessage(e);
}

/** Upload a chart screenshot and get the platform's reading of it. Educational information, not financial advice. */
export function ChartImagePage() {
  usePageTitle(tr('Chart image'));
  return (
    <Page>
      <PageHeader title={tr('Chart image')} description={tr('Upload a chart screenshot to get its trend, patterns and levels. For learning, not financial advice.')} />
      <ChartAnalysisPanel />
    </Page>
  );
}

function QuotaText({ quota }: { quota: DailyQuota | undefined }) {
  if (!quota) return null;
  return (
    <span>
      {tr('{0} of {1} left today', [quota.remaining, quota.limit])}</span>
  );
}

function ChartAnalysisPanel() {
  const services = useServices();
  const { timeZone } = usePreferences();
  const quota = useResource('ai:chart-quota', (signal) => services.aiInsights.chartQuota({ signal }));
  const history = useResource('ai:chart-history', (signal) => services.aiInsights.chartHistory(5, { signal }));
  const [file, setFile] = useState<File | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);
  const [symbol, setSymbol] = useState('');
  const [timeframe, setTimeframe] = useState('');
  const [language, setLanguage] = useState<'' | 'ar' | 'en'>('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [shown, setShown] = useState<ChartAnalysis | null>(null);
  /** Screenshots uploaded in this visit, by analysis id: kept in the browser only, never sent back. */
  const [images, setImages] = useState<Record<string, string>>({});
  const imageUrls = useRef<string[]>([]);
  useEffect(() => () => imageUrls.current.forEach((u) => URL.revokeObjectURL(u)), []);

  // Keep a local preview URL for the selected/pasted screenshot.
  useEffect(() => {
    if (!file) {
      setPreviewUrl(null);
      return;
    }
    const url = URL.createObjectURL(file);
    setPreviewUrl(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  // Allow pasting a screenshot directly with Ctrl+V anywhere on the page.
  useEffect(() => {
    const onPaste = (e: ClipboardEvent) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      for (const item of items) {
        if (item.kind === 'file' && IMAGE_TYPES.includes(item.type)) {
          const pasted = item.getAsFile();
          if (pasted) {
            setFile(pasted);
            setError(null);
            break;
          }
        }
      }
    };
    window.addEventListener('paste', onPaste);
    return () => window.removeEventListener('paste', onPaste);
  }, []);

  const latest = shown ?? history.data?.[0] ?? null;

  const fileError = useMemo(() => {
    if (!file) return null;
    if (!IMAGE_TYPES.includes(file.type)) return tr('Use a PNG, JPEG or WebP image.');
    if (file.size > MAX_IMAGE_BYTES) return tr('The image must be 5 MB or smaller.');
    return null;
  }, [file]);

  const analyse = async () => {
    if (!file || fileError) return;
    setBusy(true);
    setError(null);
    try {
      const a = await services.aiInsights.analyseChart({
        image: file,
        fileName: file.name,
        language: language || null,
        symbol: symbol.trim() || null,
        timeframe: timeframe.trim() || null,
      });
      const url = URL.createObjectURL(file);
      imageUrls.current.push(url);
      setImages((m) => ({ ...m, [a.id]: url }));
      setShown(a);
      quota.reload();
      history.reload();
    } catch (e) {
      setError(aiErrorMessage(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Panel title={tr('Analysis')} meta={<QuotaText quota={quota.data} />}>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            void analyse();
          }}
        >
          <Field label={tr('Chart screenshot')} hint={tr('PNG, JPEG or WebP, up to 5 MB. Paste with Ctrl+V or drop an image here. The image itself is not stored.')} error={fileError ?? undefined}>
            {({ id, describedBy, invalid }) => (
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setDragging(true);
                }}
                onDragLeave={() => setDragging(false)}
                onDrop={(e) => {
                  e.preventDefault();
                  setDragging(false);
                  const dropped = e.dataTransfer.files?.[0];
                  if (dropped) setFile(dropped);
                }}
                className={`flex flex-col gap-2 rounded-lg border border-dashed p-3 transition-colors ${dragging ? 'border-accent bg-accent/5' : 'border-line bg-inset/50'}`}
              >
                <div className="flex items-center gap-2 text-xs text-fg-2">
                  <Upload aria-hidden className="size-4 shrink-0 text-fg-3" />
                  <span>{tr('Drop screenshot, paste (Ctrl+V), or choose a file')}</span>
                </div>
                <Input
                  id={id}
                  type="file"
                  accept={IMAGE_TYPES.join(',')}
                  aria-describedby={describedBy}
                  invalid={invalid}
                  onChange={(e) => setFile(e.target.files?.[0] ?? null)}
                />
                {previewUrl && !fileError && (
                  <img src={previewUrl} alt={tr('Selected chart preview')} className="max-h-36 w-full rounded border border-line object-contain bg-surface" />
                )}
              </div>
            )}
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label={tr('Symbol')} optional>
              {({ id }) => <Input id={id} value={symbol} maxLength={32} placeholder={tr('XAU/USD')} onChange={(e) => setSymbol(e.target.value)} />}
            </Field>
            <Field label={tr('Timeframe')} optional>
              {({ id }) => <Input id={id} value={timeframe} maxLength={8} placeholder="1h" onChange={(e) => setTimeframe(e.target.value)} />}
            </Field>
          </div>
          <Field label={tr('Answer language')}>
            {({ id }) => (
              <Select id={id} value={language} onChange={(e) => setLanguage(e.target.value as '' | 'ar' | 'en')}>
                <option value="">{tr('My profile’s language')}</option>
                <option value="ar">العربية</option>
                <option value="en">{tr('English')}</option>
              </Select>
            )}
          </Field>
          <FormError message={error} />
          <Button type="submit" variant="primary" icon={ImageUp} loading={busy} disabled={!file || !!fileError || busy}>{tr('Analyse chart')}</Button>
          {quota.status === 'error' && <p className="text-xs text-fg-3">{aiErrorMessage(quota.error)}</p>}
        </form>

        <div className="min-w-0">
          {latest ? (
            <ChartAnalysisView a={latest} timeZone={timeZone} imageUrl={images[latest.id] ?? null} />
          ) : history.status === 'loading' ? (
            <Loading label={tr('Loading your analyses')}>
              <SkeletonRows rows={4} />
            </Loading>
          ) : (
            <EmptyState title={tr('No analysis yet')} description={tr('Upload a chart screenshot to get the model’s reading of trend, patterns and levels.')} compact />
          )}
          {(history.data?.length ?? 0) > 1 && (
            <div className="mt-4 flex flex-wrap items-center gap-2 text-xs text-fg-3">{tr('Recent:')}{history.data?.map((h) => (
                <button key={h.id} type="button" className="rounded border border-line px-2 py-0.5 hover:bg-hover" onClick={() => setShown(h)}>
                  {formatDateTime(h.createdAt, timeZone)}
                </button>
              ))}
            </div>
          )}
        </div>
      </div>
    </Panel>
  );
}

const ACTION_LABEL = { buy: 'Buy idea', sell: 'Sell idea', wait: 'Wait' } as const;
const ENGINE_IDEA = {
  ai_setup: 'An open setup of the platform’s AI engine. Rule-based and not validated: not a recommendation.',
  triad: 'An open TRIAD setup (demo-account forward test). Advisory only, not a recommendation.',
  levels: 'No open setup in the platform’s engines for this chart, so no entry is suggested.',
} as const;
const TREND_LABEL = { up: 'Up', down: 'Down', sideways: 'Sideways' } as const;

export function ChartAnalysisView({ a, timeZone, imageUrl = null }: { a: ChartAnalysis; timeZone: string; imageUrl?: string | null }) {
  const r = a.result;
  /** The model writes in the analysis language: Arabic text needs its own direction or the dots and numbers jump. */
  const textDir = a.language === 'ar' ? 'rtl' : 'ltr';
  const header = (
    <p className="mb-3 text-xs text-fg-3">
      {tr('{0} · model {1}{2}', [formatDateTime(a.createdAt, timeZone), a.model, a.cached ? tr(' · same image as earlier (no quota used)') : ''])}
    </p>
  );
  if (a.status === 'refused' || a.status === 'error' || !r) {
    return (
      <div>
        {header}
        <EmptyState icon={ShieldAlert} title={tr('No analysis')} description={a.error?.message ?? tr('The model gave no usable answer for this image.')} compact />
      </div>
    );
  }
  if (!r.isChart) {
    return (
      <div>
        {header}
        <EmptyState title={tr('This does not look like a price chart')} description={r.summary || tr('Upload a screenshot of a candlestick or line chart.')} compact />
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-4">
      {header}
      {r.summary && (
        <p dir={textDir} className="text-sm text-fg">
          {r.summary}
        </p>
      )}
      <LevelsSource r={r} timeZone={timeZone} />
      <TriadChartReading r={r} timeZone={timeZone} lang={a.language} />
      <ChartAnnotations r={r} imageUrl={imageUrl} />
      <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
        <Stat label={tr('Trend')} value={r.trend ? tr(TREND_LABEL[r.trend]) : '—'} hint={r.trendStrength !== null ? tr('strength {0}', [formatPercent(r.trendStrength)]) : undefined} />
        <Stat label={tr('Seen as')} value={[r.symbolGuess, r.timeframeGuess].filter(Boolean).join(' ') || '—'} />
        <Stat label={tr('Support')} value={<span className="num text-sm">{r.supportLevels.map((x) => formatNumber(x, 2)).join(' · ') || '—'}</span>} />
        <Stat label={tr('Resistance')} value={<span className="num text-sm">{r.resistanceLevels.map((x) => formatNumber(x, 2)).join(' · ') || '—'}</span>} />
      </dl>
      {r.idea && (
        <div className="rounded-md border border-line bg-inset p-3">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={r.idea.action === 'buy' ? 'up' : r.idea.action === 'sell' ? 'down' : 'neutral'}>{tr(ACTION_LABEL[r.idea.action])}</Badge>
            {r.engine ? (
              <span className="text-xs text-fg-3">{tr(ENGINE_IDEA[r.engine.setupSource])}</span>
            ) : (
              r.idea.confidence !== null && (
                <span className="text-xs text-fg-3">{tr('model confidence {0} (the model’s own estimate, not a probability of profit)', [formatPercent(r.idea.confidence)])}</span>
              )
            )}
          </div>
          {r.idea.action === 'wait' && r.idea.entryLow !== null && r.idea.entryHigh !== null && (
            <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-5">
              <Stat label={tr('Zone to watch')} value={<span className="num">{`${formatNumber(r.idea.entryLow, 2)} – ${formatNumber(r.idea.entryHigh, 2)}`}</span>} />
            </dl>
          )}
          {r.idea.action !== 'wait' && (
            <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-5">
              <Stat label={tr('Entry')} value={<span className="num">{formatNumber(r.idea.entry, 2)}</span>} />
              <Stat
                label={tr('Entry zone')}
                value={
                  <span className="num">
                    {r.idea.entryLow !== null && r.idea.entryHigh !== null ? `${formatNumber(r.idea.entryLow, 2)} – ${formatNumber(r.idea.entryHigh, 2)}` : '—'}
                  </span>
                }
              />
              <Stat label={tr('Stop')} value={<span className="num">{formatNumber(r.idea.stopLoss, 2)}</span>} />
              <Stat label={tr('Target')} value={<span className="num">{formatNumber(r.idea.takeProfit, 2)}</span>} />
              <Stat label={tr('Reward : risk')} value={<span className="num">{r.idea.riskReward === null ? '—' : `${formatNumber(r.idea.riskReward, 2)} : 1`}</span>} />
            </dl>
          )}
        </div>
      )}
      {r.patterns.length > 0 && (
        <ul className="flex flex-col gap-1 text-sm">
          {r.patterns.map((p) => (
            <li key={p.name} dir={textDir}>
              <span className="font-medium">{p.name}</span> <span className="text-xs text-fg-3">({formatPercent(p.confidence)})</span> — <span className="text-fg-2">{p.description}</span>
            </li>
          ))}
        </ul>
      )}
      {r.indicatorsSeen.length > 0 && (
        <p dir={textDir} className="text-sm text-fg-2">
          {r.indicatorsSeen.map((i) => `${i.name}: ${i.reading}`).join(' · ')}
        </p>
      )}
      {r.reasoning.length > 0 && (
        <ul className="list-disc ps-5 text-sm text-fg-2">
          {r.reasoning.map((x) => (
            <li key={x} dir={textDir}>
              {x}
            </li>
          ))}
        </ul>
      )}
      {r.warnings.length > 0 && (
        <ul className="list-disc ps-5 text-sm text-warning">
          {r.warnings.map((x) => (
            <li key={x} dir={textDir}>
              {x}
            </li>
          ))}
        </ul>
      )}
      {r.modelReading && (
        <details className="rounded-md border border-line p-3 text-sm">
          <summary className="cursor-pointer text-xs text-fg-3">{tr('What the vision model read from the image')}</summary>
          <div className="mt-2 flex flex-col gap-1 text-fg-2">
            {r.modelReading.summary && <p dir={textDir}>{r.modelReading.summary}</p>}
            <p className="num text-xs">{tr('Trend {0} · Support {1} · Resistance {2}', [r.modelReading.trend ? tr(TREND_LABEL[r.modelReading.trend]) : '—', r.modelReading.supportLevels.map((x) => formatNumber(x, 2)).join(' · ') || '—', r.modelReading.resistanceLevels.map((x) => formatNumber(x, 2)).join(' · ') || '—'])}
            </p>
          </div>
        </details>
      )}
      <p dir={textDir} className="text-xs text-fg-3">
        {r.disclaimer}
      </p>
    </div>
  );
}

const SKIPPED = {
  not_covered: 'The platform has no recent candles for this symbol and timeframe, so the levels are the vision model’s reading of the image.',
  no_last_candle: 'The model could not read the last candle, so the chart could not be matched to the platform’s data; the levels are the model’s reading.',
  no_alignment: 'The last candle on the image matches none of the platform’s recent candles (another market, broker or time), so the levels are the model’s reading.',
  error: 'The platform’s engine was not available for this analysis, so the levels are the model’s reading.',
} as const;

function LevelsSource({ r, timeZone }: { r: NonNullable<ChartAnalysis['result']>; timeZone: string }) {
  if (!r.engine) {
    return (
      <p className="flex flex-wrap items-center gap-2 text-xs text-fg-3">
        <Badge tone="neutral">{tr('Levels read by the model')}</Badge>
        {tr(SKIPPED[r.engineSkipped ?? 'not_covered'])}
      </p>
    );
  }
  const e = r.engine;
  return (
    <p className="flex flex-wrap items-center gap-2 text-xs text-fg-3">
      <Badge tone="accent">{tr('Levels from the platform’s engine')}</Badge>
      <span className="num">
        {tr('{0} {1} · {2} real candles to {3} · last close {4}', [e.symbol, e.timeframe, e.bars, formatDateTime(e.asOf, timeZone), formatNumber(e.lastClose, 2)])}
      </span>
      {e.alignment === 'latest' && (
        <span>{tr('The image’s last candle could not be read, so the chart is taken as current and the latest candle is used: for an older chart these are today’s levels.')}</span>
      )}
    </p>
  );
}
