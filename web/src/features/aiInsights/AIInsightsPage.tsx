import { ImageUp, RotateCw, ShieldAlert } from 'lucide-react';
import { useEffect, useMemo, useRef, useState } from 'react';
import { usePreferences, useServices } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Field, FormError, Input, Select } from '@/components/ui/Form';
import { Page, PageHeader, Panel, Stat } from '@/components/ui/Panel';
import { EmptyState, ErrorState, Loading, SkeletonRows } from '@/components/ui/StateViews';
import { TableRegion, Td, Th } from '@/components/ui/Table';
import { VOLATILITY_PENDING_TEXT, type ChartAnalysis, type DailyQuota, type Quantiles, type VolatilityToday } from '@/domain/aiInsights';
import type { BackendInstrument } from '@/domain/strategies';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { formatDateTime, formatNumber, formatPercent } from '@/lib/format';
import { isApiError, userMessage } from '@/services/errors';
import { ChartAnnotations } from './ChartAnnotations';
import { TriadChartReading } from './TriadChartReading';
import { TriadPanel } from './TriadPanel';

const MAX_IMAGE_BYTES = 5 * 1024 * 1024;
const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/webp'];

/** A 503 from a Gemini feature means the server has it switched off or the model is busy. */
function aiErrorMessage(e: unknown): string {
  if (isApiError(e) && e.status === 503) return 'This AI feature is not available on the server right now (switched off or busy). Try again later.';
  if (isApiError(e) && e.kind === 'rate_limited') return 'You have used today’s quota for this feature. It resets at 00:00 UTC.';
  return userMessage(e);
}

const pct = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${formatNumber(v, 2)}%`);
/** p20–p80: where about 60% of past days' ranges fell. Not a target, not an expected high/low. */
const typical = (q: Quantiles | null, fmt: (v: number | null) => string) => (q ? `${fmt(q.p20)} – ${fmt(q.p80)}` : '—');

/**
 * AI outputs the backend serves next to AI setups: today's expected move,
 * personal recommendations and chart-image analysis. Values are shown as the
 * backend sends them. Nothing here is financial advice.
 */
export function AIInsightsPage() {
  usePageTitle('AI insights');
  const services = useServices();
  const instruments = useResource('instruments:all', (signal) => services.instruments.list({ signal }));

  return (
    <Page>
      <PageHeader
        eyebrow="Research · AI"
        title="AI insights"
        description="What the platform’s AI engine and models publish today. Educational information, not financial advice: every figure is an estimate and none is guaranteed."
      />
      <div className="grid gap-5 xl:grid-cols-2">
        <VolatilityPanel instruments={instruments.data ?? []} />
        <RecommendationsPanel />
      </div>
      <ChartAnalysisPanel />
      <TriadPanel />
    </Page>
  );
}

/* ------------------------------------------------------- expected move */

function VolatilityPanel({ instruments }: { instruments: BackendInstrument[] }) {
  const services = useServices();
  const { timeZone } = usePreferences();
  const active = instruments.filter((i) => i.isActive);
  const gold = active.find((i) => i.symbol.replace('/', '').toUpperCase() === 'XAUUSD');
  const [picked, setPicked] = useState('');
  const instrumentId = picked || gold?.id || active[0]?.id || '';
  const res = useResource(`ai:volatility:${instrumentId}`, (signal) =>
    instrumentId ? services.aiInsights.volatilityToday(instrumentId, { signal }) : Promise.resolve(null),
  );

  return (
    <Panel
      title="Today’s typical range"
      meta={<span>New York trading day, 02:00–16:45</span>}
      actions={
        active.length > 1 && (
          <Select aria-label="Instrument" value={instrumentId} onChange={(e) => setPicked(e.target.value)} className="w-36">
            {active.map((i) => (
              <option key={i.id} value={i.id}>
                {i.symbol}
              </option>
            ))}
          </Select>
        )
      }
    >
      {res.status === 'loading' ? (
        <Loading label="Loading today’s typical range">
          <SkeletonRows rows={3} />
        </Loading>
      ) : res.status === 'error' && !res.data ? (
        <ErrorState error={res.error} onRetry={res.reload} compact />
      ) : !res.data ? (
        <EmptyState title="No instrument" description="No active instrument on the backend yet." compact />
      ) : (
        <VolatilityCard v={res.data} timeZone={timeZone} />
      )}
    </Panel>
  );
}

function VolatilityCard({ v, timeZone }: { v: VolatilityToday; timeZone: string }) {
  if (v.status !== 'ok') {
    return (
      <EmptyState
        title={`Not published yet for ${v.day}`}
        description={v.reason ? VOLATILITY_PENDING_TEXT[v.reason] : 'The AI engine has not published today’s typical range.'}
        compact
      />
    );
  }
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-2">
        {v.levelLabel && (
          <Badge tone="neutral" title="Describes how active the day may be. No direction, no trade.">
            {v.levelLabel.en} · <span dir="rtl">{v.levelLabel.ar}</span>
          </Badge>
        )}
        <span className="text-xs text-fg-3">
          {v.day} · model {v.model ?? '—'} · published {formatDateTime(v.createdAt, timeZone)}
        </span>
      </div>
      <dl className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <Stat label="Typical move size" value={<span className="num">{pct(v.expectedMovePct)}</span>} hint="Size of the day’s range, not its direction" />
        <Stat label="Typical range % (p20–p80)" value={<span className="num text-sm">{typical(v.rangePct, pct)}</span>} hint={`median ${pct(v.rangePct?.p50)}`} />
        <Stat
          label="Typical range USD (p20–p80)"
          value={<span className="num text-sm">{typical(v.rangeUsd, (x) => formatNumber(x, 2))}</span>}
          hint={`median ${formatNumber(v.rangeUsd?.p50, 2)}`}
        />
      </dl>
      <p className="text-xs text-fg-3">
        The typical range is where the day’s high-to-low range fell on about 60% of past days. It is not a target and not an expected high or low. The
        activity label (quiet, normal, lively, very lively) is a description only: it implies no direction and no trade.
      </p>
    </div>
  );
}

/* ----------------------------------------------------- recommendations */

function RecommendationsPanel() {
  const services = useServices();
  const { timeZone } = usePreferences();
  const res = useResource('ai:recommendations', (signal) => services.aiInsights.recommendations(10, { signal }));
  const items = res.data ?? [];

  return (
    <Panel
      title="Recommended for you"
      meta={<span>Ranked by track record · advisory only</span>}
      actions={<Button size="sm" icon={RotateCw} onClick={res.reload} loading={res.isRefreshing} disabled={res.status === 'loading'} aria-label="Refresh recommendations" />}
      flush
    >
      {res.status === 'loading' ? (
        <Loading label="Loading recommendations">
          <SkeletonRows rows={4} className="p-4" />
        </Loading>
      ) : res.status === 'error' && !res.data ? (
        <ErrorState error={res.error} onRetry={res.reload} compact />
      ) : items.length === 0 ? (
        <EmptyState
          title="Nothing actionable right now"
          description="Recommendations come from the rule-based setups of instruments you follow (Rule-based setups page) and the strategies you activated."
          compact
        />
      ) : (
        <TableRegion label="Recommendations">
          <thead>
            <tr>
              <Th>Market</Th>
              <Th>Source</Th>
              <Th>Side</Th>
              <Th numeric>Score</Th>
              <Th numeric>Track record</Th>
              <Th>Why</Th>
            </tr>
          </thead>
          <tbody>
            {items.map((r) => (
              <tr key={r.id} className="hover:bg-hover">
                <Td className="font-medium">
                  {r.symbol} <span className="text-fg-3">{r.timeframe}</span>
                  <div className="text-xs font-normal text-fg-3">{formatDateTime(r.generatedAt, timeZone)}</div>
                </Td>
                <Td className="text-fg-2">{r.source === 'ai' ? `Rule-based setup · ${r.strategyKey}` : r.strategyKey}</Td>
                <Td>
                  <Badge tone={r.direction === 'buy' ? 'up' : 'down'}>{r.direction === 'buy' ? 'Buy' : 'Sell'}</Badge>
                </Td>
                {r.source === 'ai' ? (
                  // v1 setups are rule-based and unvalidated: no score and no win rate next to them
                  <>
                    <Td numeric className="text-fg-3">—</Td>
                    <Td numeric className="text-fg-3">—</Td>
                    <Td className="text-xs text-fg-2">Rule-based setup, not validated: no score or win rate is shown.</Td>
                  </>
                ) : (
                  <>
                    <Td numeric className="text-forecast">
                      {formatPercent(r.score)}
                    </Td>
                    <Td numeric className="text-fg-2">
                      {r.trackRecord.decided > 0 ? `${formatPercent(r.trackRecord.hitRate)} of ${r.trackRecord.decided}` : 'No history'}
                    </Td>
                    <Td className="text-xs text-fg-2">{r.scoreReasons.join(' · ') || '—'}</Td>
                  </>
                )}
              </tr>
            ))}
          </tbody>
        </TableRegion>
      )}
      <p className="border-t border-line px-4 py-2 text-xs text-fg-3">
        The score ranks your strategies’ open signals by their past results. It is not a probability of profit and not a promise.
      </p>
    </Panel>
  );
}

/* ------------------------------------------------------ chart analysis */

function QuotaText({ quota }: { quota: DailyQuota | undefined }) {
  if (!quota) return null;
  return (
    <span>
      {quota.remaining} of {quota.limit} left today
    </span>
  );
}

function ChartAnalysisPanel() {
  const services = useServices();
  const { timeZone } = usePreferences();
  const quota = useResource('ai:chart-quota', (signal) => services.aiInsights.chartQuota({ signal }));
  const history = useResource('ai:chart-history', (signal) => services.aiInsights.chartHistory(5, { signal }));
  const [file, setFile] = useState<File | null>(null);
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
  const latest = shown ?? history.data?.[0] ?? null;

  const fileError = useMemo(() => {
    if (!file) return null;
    if (!IMAGE_TYPES.includes(file.type)) return 'Use a PNG, JPEG or WebP image.';
    if (file.size > MAX_IMAGE_BYTES) return 'The image must be 5 MB or smaller.';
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
    <Panel title="Chart image analysis" meta={<QuotaText quota={quota.data} />}>
      <div className="grid gap-5 lg:grid-cols-[minmax(0,20rem)_minmax(0,1fr)]">
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            void analyse();
          }}
        >
          <Field label="Chart screenshot" hint="PNG, JPEG or WebP, up to 5 MB. The image itself is not stored." error={fileError ?? undefined}>
            {({ id, describedBy, invalid }) => (
              <Input
                id={id}
                type="file"
                accept={IMAGE_TYPES.join(',')}
                aria-describedby={describedBy}
                invalid={invalid}
                onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              />
            )}
          </Field>
          <div className="grid grid-cols-2 gap-3">
            <Field label="Symbol" optional>
              {({ id }) => <Input id={id} value={symbol} maxLength={32} placeholder="XAU/USD" onChange={(e) => setSymbol(e.target.value)} />}
            </Field>
            <Field label="Timeframe" optional>
              {({ id }) => <Input id={id} value={timeframe} maxLength={8} placeholder="1h" onChange={(e) => setTimeframe(e.target.value)} />}
            </Field>
          </div>
          <Field label="Answer language">
            {({ id }) => (
              <Select id={id} value={language} onChange={(e) => setLanguage(e.target.value as '' | 'ar' | 'en')}>
                <option value="">My profile’s language</option>
                <option value="ar">العربية</option>
                <option value="en">English</option>
              </Select>
            )}
          </Field>
          <FormError message={error} />
          <Button type="submit" variant="primary" icon={ImageUp} loading={busy} disabled={!file || !!fileError || busy}>
            Analyse chart
          </Button>
          {quota.status === 'error' && <p className="text-xs text-fg-3">{aiErrorMessage(quota.error)}</p>}
        </form>

        <div className="min-w-0">
          {latest ? (
            <ChartAnalysisView a={latest} timeZone={timeZone} imageUrl={images[latest.id] ?? null} />
          ) : history.status === 'loading' ? (
            <Loading label="Loading your analyses">
              <SkeletonRows rows={4} />
            </Loading>
          ) : (
            <EmptyState title="No analysis yet" description="Upload a chart screenshot to get the model’s reading of trend, patterns and levels." compact />
          )}
          {(history.data?.length ?? 0) > 1 && (
            <div className="mt-4 flex flex-wrap items-center gap-2 text-xs text-fg-3">
              Recent:
              {history.data?.map((h) => (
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
      {formatDateTime(a.createdAt, timeZone)} · model {a.model}
      {a.cached ? ' · same image as earlier (no quota used)' : ''}
    </p>
  );
  if (a.status === 'refused' || a.status === 'error' || !r) {
    return (
      <div>
        {header}
        <EmptyState icon={ShieldAlert} title="No analysis" description={a.error?.message ?? 'The model gave no usable answer for this image.'} compact />
      </div>
    );
  }
  if (!r.isChart) {
    return (
      <div>
        {header}
        <EmptyState title="This does not look like a price chart" description={r.summary || 'Upload a screenshot of a candlestick or line chart.'} compact />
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
        <Stat label="Trend" value={r.trend ? TREND_LABEL[r.trend] : '—'} hint={r.trendStrength !== null ? `strength ${formatPercent(r.trendStrength)}` : undefined} />
        <Stat label="Seen as" value={[r.symbolGuess, r.timeframeGuess].filter(Boolean).join(' ') || '—'} />
        <Stat label="Support" value={<span className="num text-sm">{r.supportLevels.map((x) => formatNumber(x, 2)).join(' · ') || '—'}</span>} />
        <Stat label="Resistance" value={<span className="num text-sm">{r.resistanceLevels.map((x) => formatNumber(x, 2)).join(' · ') || '—'}</span>} />
      </dl>
      {r.idea && (
        <div className="rounded-md border border-line bg-inset p-3">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={r.idea.action === 'buy' ? 'up' : r.idea.action === 'sell' ? 'down' : 'neutral'}>{ACTION_LABEL[r.idea.action]}</Badge>
            {r.engine ? (
              <span className="text-xs text-fg-3">{ENGINE_IDEA[r.engine.setupSource]}</span>
            ) : (
              r.idea.confidence !== null && (
                <span className="text-xs text-fg-3">model confidence {formatPercent(r.idea.confidence)} (the model’s own estimate, not a probability of profit)</span>
              )
            )}
          </div>
          {r.idea.action === 'wait' && r.idea.entryLow !== null && r.idea.entryHigh !== null && (
            <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-5">
              <Stat label="Zone to watch" value={<span className="num">{`${formatNumber(r.idea.entryLow, 2)} – ${formatNumber(r.idea.entryHigh, 2)}`}</span>} />
            </dl>
          )}
          {r.idea.action !== 'wait' && (
            <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-5">
              <Stat label="Entry" value={<span className="num">{formatNumber(r.idea.entry, 2)}</span>} />
              <Stat
                label="Entry zone"
                value={
                  <span className="num">
                    {r.idea.entryLow !== null && r.idea.entryHigh !== null ? `${formatNumber(r.idea.entryLow, 2)} – ${formatNumber(r.idea.entryHigh, 2)}` : '—'}
                  </span>
                }
              />
              <Stat label="Stop" value={<span className="num">{formatNumber(r.idea.stopLoss, 2)}</span>} />
              <Stat label="Target" value={<span className="num">{formatNumber(r.idea.takeProfit, 2)}</span>} />
              <Stat label="Reward : risk" value={<span className="num">{r.idea.riskReward === null ? '—' : `${formatNumber(r.idea.riskReward, 2)} : 1`}</span>} />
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
          <summary className="cursor-pointer text-xs text-fg-3">What the vision model read from the image</summary>
          <div className="mt-2 flex flex-col gap-1 text-fg-2">
            {r.modelReading.summary && <p dir={textDir}>{r.modelReading.summary}</p>}
            <p className="num text-xs">
              Trend {r.modelReading.trend ? TREND_LABEL[r.modelReading.trend] : '—'} · Support {r.modelReading.supportLevels.map((x) => formatNumber(x, 2)).join(' · ') || '—'} · Resistance{' '}
              {r.modelReading.resistanceLevels.map((x) => formatNumber(x, 2)).join(' · ') || '—'}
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
        <Badge tone="neutral">Levels read by the model</Badge>
        {SKIPPED[r.engineSkipped ?? 'not_covered']}
      </p>
    );
  }
  const e = r.engine;
  return (
    <p className="flex flex-wrap items-center gap-2 text-xs text-fg-3">
      <Badge tone="accent">Levels from the platform’s engine</Badge>
      <span className="num">
        {e.symbol} {e.timeframe} · {e.bars} real candles to {formatDateTime(e.asOf, timeZone)} · last close {formatNumber(e.lastClose, 2)}
      </span>
      {e.alignment === 'latest' && (
        <span>The image’s last candle could not be read, so the chart is taken as current and the latest candle is used: for an older chart these are today’s levels.</span>
      )}
    </p>
  );
}
