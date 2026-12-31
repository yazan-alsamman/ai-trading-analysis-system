import { Badge } from '@/components/ui/Badge';
import type { ChartAnalysis, TriadChartSignal } from '@/domain/aiInsights';
import { tr } from '@/lib/i18n';
import { formatDateTime, formatNumber } from '@/lib/format';

/** Why TRIAD gave no reading; "off" and "not_gold" show nothing (no TRIAD for that chart at all). */
const TRIAD_SKIPPED: Record<string, string> = {
  unsupported_timeframe: 'TRIAD reads M1 to H4 charts only.',
  not_aligned: 'The image’s last candle was not matched to a platform candle, so TRIAD was not asked.',
  alignment_failed: 'TRIAD’s own candle differs from the image’s last candle, so it gave no reading.',
  busy: 'TRIAD is busy right now. Try again in a minute.',
  timeout: 'TRIAD did not answer in time.',
  unavailable: 'TRIAD is not available right now.',
  no_bars: 'TRIAD has no candles for that time.',
  rejected: 'TRIAD did not accept this request.',
  bad_response: 'TRIAD’s answer could not be read.',
};

/** Objective, IP-safe reading of a chart signal: no internal brain codes, thresholds, or raw SHAP weights. */
function SignalLine({ s, lang }: { s: TriadChartSignal; lang: 'ar' | 'en' }) {
  const cleanFactors = s.factors
    .map((f) => ({
      key: f.feature,
      effect: f.effect,
      text: (lang === 'ar' ? f.meaningAr : f.meaning) ?? f.meaning ?? null,
    }))
    .filter((f): f is { key: string; effect: 'for' | 'against'; text: string } => Boolean(f.text && !/^[a-z0-9]+_[a-z0-9_]+$/i.test(f.text)));

  return (
    <li className="space-y-1">
      <div className="flex flex-wrap items-center gap-2">
        {s.side && <Badge tone={s.side === 'buy' ? 'up' : 'down'}>{s.side === 'buy' ? tr('Buy') : tr('Sell')}</Badge>}
        {s.timeNy && <span className="text-fg-3">{tr('{0} New York', [s.timeNy])}</span>}
      </div>
      {cleanFactors.length > 0 && (
        <ul className="ms-4 space-y-0.5" aria-label={tr('Market factors')}>
          {cleanFactors.map((f) => (
            <li key={f.key} className="flex items-baseline gap-2">
              <Badge tone={f.effect === 'for' ? 'up' : 'down'}>{f.effect === 'for' ? tr('For') : tr('Against')}</Badge>
              <span dir={lang === 'ar' ? 'rtl' : undefined}>{f.text}</span>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

/**
 * TRIAD's reading of the same chart: keeps market factors and levels objective without leaking
 * internal engine names, score thresholds, or raw SHAP contributions.
 */
export function TriadChartReading({
  r,
  timeZone,
  lang,
}: {
  r: NonNullable<ChartAnalysis['result']>;
  timeZone: string;
  lang: 'ar' | 'en';
}) {
  const t = r.triad;
  if (!t) {
    const why = r.triadSkipped ? TRIAD_SKIPPED[r.triadSkipped] : undefined;
    if (!why) return null;
    return (
      <p className="flex flex-wrap items-center gap-2 text-xs text-fg-3">
        <Badge tone="demo">{tr('TRIAD')}</Badge>
        {tr(why)}
      </p>
    );
  }
  const details = lang === 'ar' ? 'تفاصيل' : 'Details';
  const textDir = lang === 'ar' ? 'rtl' : undefined;
  return (
    <section className="space-y-3 rounded-md border border-line p-3 text-sm" aria-label={tr('TRIAD reading')}>
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="demo">{t.label}</Badge>
        <Badge tone={t.verdict === 'SIGNAL' ? 'accent' : 'neutral'}>{t.verdict === 'SIGNAL' ? tr('TRIAD signal now') : tr('TRIAD: no trade now')}</Badge>
        <span className="num text-xs text-fg-3">
          {t.timeframe}
          {t.candleAt !== null ? tr(' · candle {0}', [formatDateTime(t.candleAt, timeZone)]) : ''}
          {t.price !== null ? tr(' · price {0}', [formatNumber(t.price, 2)]) : ''}
        </span>
      </div>
      {t.text && (
        <p className="leading-relaxed text-fg" dir={textDir} data-testid="triad-text">
          {t.text}
        </p>
      )}
      <details className="group">
        <summary className="cursor-pointer text-xs text-fg-2" dir={textDir}>
          {details}
        </summary>
        <div className="mt-2 space-y-3">
          {t.session && <p className="text-xs text-fg-2">{tr('Session: {0}', [t.session])}</p>}
          {t.signalsNow.length > 0 && (
            <ul className="space-y-2" aria-label={tr('TRIAD signals now')}>
              {t.signalsNow.map((s, idx) => (
                <SignalLine key={`${s.timeNy ?? ''}-${idx}`} s={s} lang={lang} />
              ))}
            </ul>
          )}
          {t.levels.length > 0 && (
            <p className="text-xs text-fg-2">
              {tr('Levels:')}{' '}
              <span className="num">
                {t.levels
                  .map((l) => `${l.name} ${formatNumber(l.price, 2)}${l.distanceUsd !== null ? ` (${formatNumber(l.distanceUsd, 1)} $ ${l.where ?? ''})` : ''}`)
                  .join(' · ')}
              </span>
            </p>
          )}
          {t.nextRelease && <p className="text-xs text-fg-2">{tr('Next high-impact USD release: {0}', [t.nextRelease])}</p>}
          {t.rangeSignals.length > 0 && (
            <div>
              <p className="text-xs text-fg-2">{tr('Signals on this chart’s range ({0})', [t.rangeSignals.length])}</p>
              <ul className="mt-2 space-y-2">
                {t.rangeSignals.map((s, i) => (
                  <SignalLine key={`${s.timeNy ?? ''}-${i}`} s={s} lang={lang} />
                ))}
              </ul>
            </div>
          )}
          {t.nearMisses.length > 0 && (
            <div>
              <p className="text-xs text-fg-2">{tr('Near misses ({0})', [t.nearMisses.length])}</p>
              <ul className="mt-2 space-y-2">
                {t.nearMisses.map((s, i) => (
                  <SignalLine key={`${s.timeNy ?? ''}-${i}`} s={s} lang={lang} />
                ))}
              </ul>
            </div>
          )}
          {t.verdict === 'SIGNAL' && t.conditions.length > 0 && (
            <ul className="space-y-1 text-xs text-fg-2" aria-label={tr('TRIAD conditions')}>
              {t.conditions.map((c, i) => (
                <li key={i} dir={textDir}>
                  {c.side && <Badge tone={c.side === 'buy' ? 'up' : 'down'}>{c.side === 'buy' ? tr('Buy') : tr('Sell')}</Badge>} {c.text}
                  {c.status ? <span className="text-fg-3"> ({c.status})</span> : null}
                </li>
              ))}
            </ul>
          )}
        </div>
      </details>
      <p className="text-xs text-fg-3" dir={textDir}>
        {t.disclaimer}
      </p>
    </section>
  );
}
