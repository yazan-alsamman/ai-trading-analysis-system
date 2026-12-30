import { Badge } from '@/components/ui/Badge';
import type { ChartAnalysis, TriadChartSignal } from '@/domain/aiInsights';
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

function SignalLine({ s, lang }: { s: TriadChartSignal; lang: 'ar' | 'en' }) {
  return (
    <li className="space-y-1">
      <div className="flex flex-wrap items-center gap-2">
        <span className="font-medium text-fg">{s.brain}</span>
        {s.side && <Badge tone={s.side === 'buy' ? 'up' : 'down'}>{s.side === 'buy' ? 'Buy' : 'Sell'}</Badge>}
        {s.timeNy && <span className="text-fg-3">{s.timeNy} New York</span>}
        {s.score !== null && s.threshold !== null && (
          <span className="num text-fg-3">
            score {formatNumber(s.score, 3)} vs threshold {formatNumber(s.threshold, 3)}
          </span>
        )}
      </div>
      {s.factors.length > 0 && (
        <ul className="ms-4 space-y-0.5" aria-label={`${s.brain} factors`}>
          {s.factors.map((f) => (
            <li key={f.feature} className="flex items-baseline gap-2">
              <Badge tone={f.effect === 'for' ? 'up' : 'down'}>{f.effect === 'for' ? 'For' : 'Against'}</Badge>
              <span dir={lang === 'ar' && f.meaningAr ? 'rtl' : undefined}>
                {(lang === 'ar' ? f.meaningAr : f.meaning) ?? f.meaning ?? f.feature}
              </span>
              <span className="num ms-auto text-fg-3">{`${f.shap > 0 ? '+' : ''}${formatNumber(f.shap, 3)}`}</span>
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

/**
 * TRIAD's reading of the same chart (triad-explain/0.1): Fadi's engine on a demo account, asked
 * with our matched candle. On NO_TRADE the backend sends no trigger conditions, so none are shown.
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
        <Badge tone="demo">TRIAD</Badge>
        {why}
      </p>
    );
  }
  const details = lang === 'ar' ? 'تفاصيل' : 'Details';
  const textDir = lang === 'ar' ? 'rtl' : undefined;
  return (
    <section className="space-y-3 rounded-md border border-line p-3 text-sm" aria-label="TRIAD reading">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="demo">{t.label}</Badge>
        <Badge tone={t.verdict === 'SIGNAL' ? 'accent' : 'neutral'}>{t.verdict === 'SIGNAL' ? 'TRIAD signal now' : 'TRIAD: no trade now'}</Badge>
        <span className="num text-xs text-fg-3">
          {t.timeframe}
          {t.candleAt !== null ? ` · candle ${formatDateTime(t.candleAt, timeZone)}` : ''}
          {t.price !== null ? ` · price ${formatNumber(t.price, 2)}` : ''}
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
          {t.session && <p className="text-xs text-fg-2">Session: {t.session}</p>}
          {t.signalsNow.length > 0 && (
            <ul className="space-y-2" aria-label="TRIAD signals now">
              {t.signalsNow.map((s) => (
                <SignalLine key={`${s.brain}-${s.timeNy}`} s={s} lang={lang} />
              ))}
            </ul>
          )}
          {t.levels.length > 0 && (
            <p className="text-xs text-fg-2">
              Levels:{' '}
              <span className="num">
                {t.levels
                  .map((l) => `${l.name} ${formatNumber(l.price, 2)}${l.distanceUsd !== null ? ` (${formatNumber(l.distanceUsd, 1)} $ ${l.where ?? ''})` : ''}`)
                  .join(' · ')}
              </span>
            </p>
          )}
          {t.nextRelease && <p className="text-xs text-fg-2">Next high-impact USD release: {t.nextRelease}</p>}
          {t.rangeSignals.length > 0 && (
            <div>
              <p className="text-xs text-fg-2">Signals on this chart’s range ({t.rangeSignals.length})</p>
              <ul className="mt-2 space-y-2">
                {t.rangeSignals.map((s, i) => (
                  <SignalLine key={`${s.brain}-${s.timeNy}-${i}`} s={s} lang={lang} />
                ))}
              </ul>
            </div>
          )}
          {t.nearMisses.length > 0 && (
            <div>
              <p className="text-xs text-fg-2">Near misses ({t.nearMisses.length})</p>
              <ul className="mt-2 space-y-2">
                {t.nearMisses.map((s, i) => (
                  <SignalLine key={`${s.brain}-${s.timeNy}-${i}`} s={s} lang={lang} />
                ))}
              </ul>
            </div>
          )}
          {t.verdict === 'SIGNAL' && t.conditions.length > 0 && (
            <ul className="space-y-1 text-xs text-fg-2" aria-label="TRIAD conditions">
              {t.conditions.map((c, i) => (
                <li key={i} dir={textDir}>
                  {c.side && <Badge tone={c.side === 'buy' ? 'up' : 'down'}>{c.side === 'buy' ? 'Buy' : 'Sell'}</Badge>} {c.text}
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
