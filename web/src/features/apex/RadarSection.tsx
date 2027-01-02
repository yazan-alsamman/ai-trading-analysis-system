import { BellPlus, Bot, CandlestickChart, Radar as RadarIcon } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { usePreferences, useServices, useToast } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Field, Input } from '@/components/ui/Form';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/StateViews';
import type { ApexNearMiss, ApexRadar, ApexWhatIfResult } from '@/domain/apex';
import { isInstrumentSymbol } from '@/domain/instruments';
import type { Resource } from '@/hooks/useResource';
import { cn } from '@/lib/cn';
import { formatDateTime, formatNumber } from '@/lib/format';
import { isApiError, userMessage } from '@/services/errors';
import { strategyTitle, type UiLang } from './apexText';
import { Num, SideBadge, SubscriptionNotice } from './apexUi';
import { cleanRadarCondition, nearMissPrice, nearMissSignedDistance } from './radarUtils';

/** Convert distance in USD into a 0–100 proximity fill (0 = far >= $60, 100 = right on level). */
function proximityPct(distanceUsd: number | null): number {
  if (distanceUsd == null || !Number.isFinite(distanceUsd)) return 0;
  return Math.max(8, Math.min(100, Math.round((1 - Math.min(Math.abs(distanceUsd), 60) / 60) * 100)));
}

/** What may come next: the strategies closest to a signal, and what a given price would trigger. */
export function RadarSection({
  radar,
  lang,
  livePrice = null,
  onAskPrice,
}: {
  radar: Resource<ApexRadar>;
  lang: UiLang;
  livePrice?: number | null;
  onAskPrice: (price: number) => void;
}) {
  const ar = lang === 'ar';
  const services = useServices();
  const { timeZone } = usePreferences();
  const { notify } = useToast();
  // Until the user types, the field follows the market price instead of a made-up one.
  const [typed, setTyped] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [alertBusy, setAlertBusy] = useState<string | null>(null);
  const [result, setResult] = useState<ApexWhatIfResult | null>(null);

  if (radar.status === 'error' && isApiError(radar.error) && radar.error.kind === 'forbidden')
    return (
      <Panel title={ar ? 'الرادار' : 'Radar'}>
        <SubscriptionNotice lang={lang} />
      </Panel>
    );

  const symbol = radar.data?.symbol ?? 'XAUUSD';
  const refPrice = livePrice ?? radar.data?.close_price ?? null;
  const value = typed ?? (refPrice === null ? '' : refPrice.toFixed(2));
  const price = Number(value);
  const valid = Number.isFinite(price) && price > 0;
  const near = radar.data?.data?.near_misses ?? [];
  // 404: the engine has not sent a radar snapshot yet. That is an empty state, not a failure.
  const nothingYet = radar.status === 'error' && isApiError(radar.error) && radar.error.kind === 'not_found';

  const runFor = async (targetPrice: number) => {
    if (!Number.isFinite(targetPrice) || targetPrice <= 0) return;
    setBusy(true);
    try {
      setResult(await services.apex.whatIf({ symbol, hypothetical_close: targetPrice }));
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setBusy(false);
    }
  };

  const quickAlert = async (n: ApexNearMiss, key: string) => {
    const trig = nearMissPrice(n);
    if (trig == null || !isInstrumentSymbol(symbol)) return;
    setAlertBusy(key);
    try {
      const above = refPrice == null ? n.direction !== 'sell' : trig >= refPrice;
      await services.alerts.create({
        symbol,
        condition: above ? 'crosses_above' : 'crosses_below',
        price: Number(trig.toFixed(2)),
        channels: ['app'],
        note: `${strategyTitle(n.pillar, lang)} (${formatNumber(trig, 2)})`,
      });
      notify(
        ar
          ? `تم ضبط تنبيه سعر عند ${formatNumber(trig, 2)}.`
          : `Price alert set at ${formatNumber(trig, 2)}.`,
        'success',
      );
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setAlertBusy(null);
    }
  };

  const sortedScenarios = result
    ? [...result.scenarios].sort((a, b) => Number(Boolean(b.would_trigger)) - Number(Boolean(a.would_trigger)))
    : [];

  return (
    <div className="grid items-start gap-5 lg:grid-cols-2">
      <Panel
        title={ar ? 'الأقرب إلى إشارة' : 'Closest to a signal'}
        meta={
          radar.data && (
            <span>
              {symbol} <Num>{formatNumber(refPrice ?? radar.data.close_price, 2)}</Num> ·{' '}
              <Num>{formatDateTime(Date.parse(radar.data.ts), timeZone)}</Num>
            </span>
          )
        }
        actions={
          isInstrumentSymbol(symbol) && near.length > 0 ? (
            <Link
              to={`/workspace?symbol=${encodeURIComponent(symbol)}&radar=1`}
              className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
            >
              <CandlestickChart aria-hidden className="size-3.5" />
              {ar ? 'اعرض على الشارت' : 'Show on chart'}
            </Link>
          ) : undefined
        }
      >
        {radar.status === 'loading' ? (
          <SkeletonRows rows={4} />
        ) : radar.status === 'error' && !radar.data && !nothingYet ? (
          <ErrorState error={radar.error} onRetry={radar.reload} compact />
        ) : near.length === 0 ? (
          <EmptyState icon={RadarIcon} compact title={ar ? 'لا يوجد شيء قريب الآن' : 'Nothing is close right now'} />
        ) : (
          <ul className="flex flex-col divide-y divide-line">
            {near.map((n, i) => {
              const rowKey = `${n.pillar}-${i}`;
              const trig = nearMissPrice(n);
              const liveDist = nearMissSignedDistance(n, refPrice);
              const pct = proximityPct(liveDist);
              const isAbove = liveDist != null ? liveDist >= 0 : n.direction !== 'sell';
              const condText = cleanRadarCondition(ar ? n.condition_ar : n.condition_en, lang, n.pillar, n.direction, trig);
              return (
                <li key={rowKey} className="flex flex-col gap-2 py-3 first:pt-0 last:pb-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <SideBadge direction={n.direction} lang={lang} />
                    <span className="text-sm font-medium text-fg">{strategyTitle(n.pillar, lang)}</span>
                    {liveDist != null && (
                      <Badge tone={Math.abs(liveDist) <= 10 ? 'accent' : 'neutral'}>
                        {isAbove ? (ar ? 'فوق السعر' : 'Above') : ar ? 'تحت السعر' : 'Below'}
                      </Badge>
                    )}
                    {trig != null && (
                      <span className="ms-auto text-sm text-fg">
                        {ar ? 'عند ' : 'at '}
                        <Num className="font-semibold">{formatNumber(trig, 2)}</Num>
                        {liveDist != null && (
                          <span className="text-xs text-fg-3">
                            {' '}
                            ({ar ? 'يبعد ' : ''}
                            <Num>${formatNumber(Math.abs(liveDist), 2)}</Num>
                            {ar ? '' : ' away'})
                          </span>
                        )}
                      </span>
                    )}
                  </div>
                  {liveDist != null && (
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-inset" aria-hidden>
                      <div
                        className={cn(
                          'h-full rounded-full transition-all',
                          Math.abs(liveDist) <= 8 ? 'bg-accent' : Math.abs(liveDist) <= 20 ? 'bg-up/70' : 'bg-fg-3/50',
                        )}
                        style={{ width: `${pct}%` }}
                      />
                    </div>
                  )}
                  {condText && <p className="text-sm text-fg-2">{condText}</p>}
                  {trig != null && (
                    <div className="flex flex-wrap items-center gap-2 pt-0.5">
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => {
                          setTyped(trig.toFixed(2));
                          void runFor(trig);
                        }}
                      >
                        {ar ? 'اختبر في «ماذا لو»' : 'Test in What-If'}
                      </Button>
                      {isInstrumentSymbol(symbol) && (
                        <Button
                          size="sm"
                          variant="ghost"
                          icon={BellPlus}
                          loading={alertBusy === rowKey}
                          onClick={() => void quickAlert(n, rowKey)}
                        >
                          {ar ? 'تنبيه عند المستوى' : 'Set alert'}
                        </Button>
                      )}
                    </div>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Panel>

      <Panel title={ar ? 'ماذا لو وصل السعر إلى؟' : 'What if price reaches…?'}>
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (valid) void runFor(price);
          }}
        >
          <div className="flex flex-wrap items-end gap-2">
            <Field label={ar ? 'السعر' : 'Price'} className="min-w-32 flex-1">
              {({ id }) => (
                <Input
                  id={id}
                  dir="ltr"
                  type="number"
                  step="0.01"
                  min="0"
                  value={value}
                  onChange={(e) => setTyped(e.target.value)}
                />
              )}
            </Field>
            <Button type="submit" loading={busy} disabled={!valid}>
              {ar ? 'احسب' : 'Check'}
            </Button>
            <Button icon={Bot} variant="primary" disabled={!valid} onClick={() => onAskPrice(price)}>
              {ar ? 'اسأل المساعد' : 'Ask the assistant'}
            </Button>
          </div>
          {valid && refPrice != null && Math.abs(price - refPrice) >= 0.05 && (
            <p className="text-xs text-fg-3">
              {ar ? 'الفرق عن السعر الحالي: ' : 'Distance from current price: '}
              <Num className={price >= refPrice ? 'text-up' : 'text-down'}>
                {price >= refPrice ? '+' : '−'}${formatNumber(Math.abs(price - refPrice), 2)} (
                {price >= refPrice ? '+' : '−'}
                {formatNumber((Math.abs(price - refPrice) / refPrice) * 100, 2)}%)
              </Num>
            </p>
          )}
          {result && (
            <div className="flex flex-col gap-2 border-t border-line pt-3">
              <p className="text-sm text-fg">{ar ? result.summary_ar : result.summary_en}</p>
              <ul className="flex flex-col divide-y divide-line">
                {sortedScenarios.map((s, i) => {
                  const trig = nearMissPrice(s);
                  const note = cleanRadarCondition(ar ? s.note_ar : s.note_en, lang, s.pillar ?? '', s.direction ?? 'buy', trig);
                  return (
                    <li key={`${s.pillar ?? ''}-${i}`} className="flex flex-col gap-1 py-2 text-sm">
                      <div className="flex flex-wrap items-center gap-2">
                        {s.direction && <SideBadge direction={s.direction} lang={lang} />}
                        <span className="text-fg">{strategyTitle(s.pillar, lang)}</span>
                        <Badge tone={s.would_trigger ? 'up' : 'neutral'} className="ms-auto">
                          {s.would_trigger ? (ar ? 'تتحقق شروطها' : 'Would trigger') : ar ? 'لا تتحقق' : 'Would not trigger'}
                        </Badge>
                      </div>
                      {note && <p className="text-xs leading-relaxed text-fg-2">{note}</p>}
                    </li>
                  );
                })}
              </ul>
            </div>
          )}
        </form>
      </Panel>
    </div>
  );
}
