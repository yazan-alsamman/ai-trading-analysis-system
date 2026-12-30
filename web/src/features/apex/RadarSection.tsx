import { Bot, Radar as RadarIcon } from 'lucide-react';
import { useState } from 'react';
import { usePreferences, useServices, useToast } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Field, Input } from '@/components/ui/Form';
import { Panel } from '@/components/ui/Panel';
import { EmptyState, ErrorState, SkeletonRows } from '@/components/ui/StateViews';
import type { ApexRadar, ApexWhatIfResult } from '@/domain/apex';
import type { Resource } from '@/hooks/useResource';
import { formatDateTime, formatNumber } from '@/lib/format';
import { isApiError, userMessage } from '@/services/errors';
import { strategyTitle, type UiLang } from './apexText';
import { Num, SideBadge, SubscriptionNotice } from './apexUi';

/** What may come next: the strategies closest to a signal, and what a given price would trigger. */
export function RadarSection({ radar, lang, onAskPrice }: { radar: Resource<ApexRadar>; lang: UiLang; onAskPrice: (price: number) => void }) {
  const ar = lang === 'ar';
  const services = useServices();
  const { timeZone } = usePreferences();
  const { notify } = useToast();
  // Until the user types, the field follows the market price instead of a made-up one.
  const [typed, setTyped] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<ApexWhatIfResult | null>(null);

  if (radar.status === 'error' && isApiError(radar.error) && radar.error.kind === 'forbidden')
    return (
      <Panel title={ar ? 'الرادار' : 'Radar'}>
        <SubscriptionNotice lang={lang} />
      </Panel>
    );

  const last = radar.data?.close_price ?? null;
  const value = typed ?? (last === null ? '' : last.toFixed(2));
  const price = Number(value);
  const valid = Number.isFinite(price) && price > 0;
  const near = radar.data?.data?.near_misses ?? [];
  // 404: the engine has not sent a radar snapshot yet. That is an empty state, not a failure.
  const nothingYet = radar.status === 'error' && isApiError(radar.error) && radar.error.kind === 'not_found';

  const run = async () => {
    setBusy(true);
    try {
      setResult(await services.apex.whatIf({ symbol: radar.data?.symbol ?? 'XAUUSD', hypothetical_close: price }));
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="grid items-start gap-5 lg:grid-cols-2">
      <Panel
        title={ar ? 'الأقرب إلى إشارة' : 'Closest to a signal'}
        meta={
          radar.data && (
            <span>
              {radar.data.symbol} <Num>{formatNumber(radar.data.close_price, 2)}</Num> · <Num>{formatDateTime(Date.parse(radar.data.ts), timeZone)}</Num>
            </span>
          )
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
            {near.map((n, i) => (
              <li key={`${n.pillar}-${i}`} className="flex flex-col gap-1.5 py-3 first:pt-0 last:pb-0">
                <div className="flex flex-wrap items-center gap-2">
                  <SideBadge direction={n.direction} lang={lang} />
                  <span className="text-sm font-medium text-fg">{strategyTitle(n.pillar, lang)}</span>
                  {n.trigger_price != null && (
                    <span className="ms-auto text-sm text-fg">
                      {ar ? 'عند ' : 'at '}
                      <Num className="font-semibold">{formatNumber(n.trigger_price, 2)}</Num>
                      {n.distance_usd != null && (
                        <span className="text-xs text-fg-3">
                          {' '}
                          ({ar ? 'يبعد ' : ''}
                          <Num>${formatNumber(Math.abs(n.distance_usd), 2)}</Num>
                          {ar ? '' : ' away'})
                        </span>
                      )}
                    </span>
                  )}
                </div>
                {(ar ? n.condition_ar : n.condition_en) && <p className="text-sm text-fg-2">{ar ? n.condition_ar : n.condition_en}</p>}
              </li>
            ))}
          </ul>
        )}
      </Panel>

      <Panel title={ar ? 'ماذا لو وصل السعر إلى؟' : 'What if price reaches…?'}>
        <form
          className="flex flex-col gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            if (valid) void run();
          }}
        >
          <div className="flex flex-wrap items-end gap-2">
            <Field label={ar ? 'السعر' : 'Price'} className="min-w-32 flex-1">
              {({ id }) => <Input id={id} dir="ltr" type="number" step="0.01" min="0" value={value} onChange={(e) => setTyped(e.target.value)} />}
            </Field>
            <Button type="submit" loading={busy} disabled={!valid}>
              {ar ? 'احسب' : 'Check'}
            </Button>
            <Button icon={Bot} variant="primary" disabled={!valid} onClick={() => onAskPrice(price)}>
              {ar ? 'اسأل المساعد' : 'Ask the assistant'}
            </Button>
          </div>
          {result && (
            <div className="flex flex-col gap-2 border-t border-line pt-3">
              <p className="text-sm text-fg">{ar ? result.summary_ar : result.summary_en}</p>
              <ul className="flex flex-col divide-y divide-line">
                {result.scenarios.map((s, i) => (
                  <li key={`${s.pillar ?? ''}-${i}`} className="flex flex-wrap items-center gap-2 py-2 text-sm">
                    {s.direction && <SideBadge direction={s.direction} lang={lang} />}
                    <span className="text-fg">{strategyTitle(s.pillar, lang)}</span>
                    <Badge tone={s.would_trigger ? 'up' : 'neutral'} className="ms-auto">
                      {s.would_trigger ? (ar ? 'تتحقق شروطها' : 'Would trigger') : ar ? 'لا تتحقق' : 'Would not trigger'}
                    </Badge>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </form>
      </Panel>
    </div>
  );
}
