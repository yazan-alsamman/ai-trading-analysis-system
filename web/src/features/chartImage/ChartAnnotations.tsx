import { ArrowDownRight, ArrowRight, ArrowUpRight, Eye, EyeOff } from 'lucide-react';
import type { ChartAnalysisResult } from '@/domain/aiInsights';
import { tr } from '@/lib/i18n';
import { cn } from '@/lib/cn';
import { formatNumber, formatPercent } from '@/lib/format';
import { useEffect, useRef, useState } from 'react';
import { fitAxis, levelsOf, spreadLabels, type Band, type Level, type LevelKind } from './chartLevels';

/**
 * Draws what the chart-image model read (support, resistance, the entry zone,
 * stop and target, the trend and the patterns) on the screenshot the user just
 * uploaded. The screenshot is never stored, so older analyses, or an answer
 * whose price axis could not be read, are drawn on a plain price scale instead.
 *
 * Placement on the image comes from `priceAxis`: two or three axis labels the
 * model read with their height in the image. A straight line through them maps
 * any price to a height. It is an approximation, so the UI says so.
 */

const STROKE: Record<LevelKind, string> = {
  support: 'var(--up)',
  resistance: 'var(--down)',
  entry: 'var(--accent)',
  stop: 'var(--down)',
  target: 'var(--up)',
  triad: 'var(--accent)',
  trigger: 'var(--accent)',
};
const DASH: Partial<Record<LevelKind, string>> = {
  support: '6 4',
  resistance: '6 4',
  triad: '2 3',
};
const BAND_FILL: Record<Band['kind'], string> = {
  entry: 'rgb(226 189 114 / 0.28)',
  risk: 'rgb(255 111 119 / 0.14)',
  reward: 'rgb(47 198 143 / 0.14)',
};
const CHIP: Record<LevelKind, string> = {
  support: 'bg-up text-white',
  resistance: 'bg-down text-white',
  entry: 'bg-accent text-accent-fg',
  stop: 'bg-down text-white',
  target: 'bg-up text-white',
  triad: 'border border-accent bg-surface/90 text-fg',
  trigger: 'bg-accent text-accent-fg',
};

/** A price scale that holds every level with some room: the fallback when the image is not usable. */
function ladderAxis(levels: Level[], bands: Band[]): { toY: (p: number) => number; ticks: number[] } | null {
  const prices = [...levels.map((l) => l.price), ...bands.flatMap((b) => [b.low, b.high])];
  if (prices.length === 0) return null;
  let lo = Math.min(...prices);
  let hi = Math.max(...prices);
  if (hi === lo) {
    lo -= Math.abs(lo) * 0.005 || 1;
    hi += Math.abs(hi) * 0.005 || 1;
  }
  const pad = (hi - lo) * 0.12;
  lo -= pad;
  hi += pad;
  const ticks = [0.1, 0.3, 0.5, 0.7, 0.9].map((f) => hi - f * (hi - lo));
  return { toY: (p) => (hi - p) / (hi - lo), ticks };
}

const TREND = {
  up: { icon: ArrowUpRight, text: 'Uptrend', tone: 'bg-up text-white' },
  down: { icon: ArrowDownRight, text: 'Downtrend', tone: 'bg-down text-white' },
  sideways: { icon: ArrowRight, text: 'Sideways', tone: 'bg-fg-3 text-white' },
} as const;

const pct = (y: number) => `${(y * 100).toFixed(3)}%`;
const inside = (y: number) => y >= -0.01 && y <= 1.01;

export function ChartAnnotations({ r, imageUrl }: { r: ChartAnalysisResult; imageUrl: string | null }) {
  const { levels, bands } = levelsOf(r);
  const imageAxis = imageUrl ? fitAxis(r.priceAxis) : null;
  const onImage = imageUrl !== null && imageAxis !== null;
  const ladder = onImage ? null : ladderAxis(levels, bands);
  const toY = imageAxis ?? ladder?.toY ?? null;
  const trend = r.trend ? TREND[r.trend] : null;
  const box = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState(256);
  const [showOverlay, setShowOverlay] = useState(true);
  useEffect(() => {
    const el = box.current;
    if (!el || typeof ResizeObserver === 'undefined') return;
    const ro = new ResizeObserver(() => setHeight(el.clientHeight || 256));
    ro.observe(el);
    return () => ro.disconnect();
  }, [imageUrl]);
  if (!toY && !trend && r.patterns.length === 0) return null;

  // TRIAD's far levels are simply not drawn; only ours are listed when off the image
  const outside = toY ? levels.filter((l) => l.kind !== 'triad' && !inside(toY(l.price))) : [];
  const visible = toY ? levels.filter((l) => inside(toY(l.price))) : [];
  const chipY = toY
    ? spreadLabels(
        visible.map((l) => toY(l.price)),
        18 / Math.max(height, 60),
      )
    : [];
  const note = onImage
    ? tr('Placed on your image by the model’s reading of the price axis: positions are approximate.')
    : imageUrl
      ? tr('The model could not read the price axis well enough to place levels on your image, so they are shown on a plain price scale.')
      : tr('The screenshot is not stored, so the levels are shown on a plain price scale.');

  return (
    <figure className="flex flex-col gap-2" data-testid="chart-annotations">
      {onImage && (
        <div className="flex justify-end">
          <button
            type="button"
            onClick={() => setShowOverlay((v) => !v)}
            className="inline-flex items-center gap-1.5 rounded-md border border-line bg-surface px-2.5 py-1 text-xs font-medium text-fg-2 hover:bg-hover hover:text-fg"
          >
            {showOverlay ? <EyeOff className="size-3.5" aria-hidden /> : <Eye className="size-3.5" aria-hidden />}
            {showOverlay ? tr('Hide levels overlay') : tr('Show levels overlay')}
          </button>
        </div>
      )}
      <div ref={box} className={cn('relative overflow-hidden rounded-md border border-line', onImage ? 'bg-inset' : 'h-64 bg-inset')} dir="ltr">
        {onImage && <img src={imageUrl} alt={tr('Your chart with the model’s levels drawn on it')} className="block h-auto w-full" />}
        {toY && (!onImage || showOverlay) && (
          <svg className="pointer-events-none absolute inset-0 h-full w-full" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
            {ladder?.ticks.map((t) => (
              <line
                key={t}
                x1="0"
                x2="100"
                y1={ladder.toY(t) * 100}
                y2={ladder.toY(t) * 100}
                stroke="var(--chart-grid)"
                strokeWidth="1"
                vectorEffect="non-scaling-stroke"
              />
            ))}
            {bands.map((b) => {
              const y1 = Math.max(0, Math.min(1, toY(b.high)));
              const y2 = Math.max(0, Math.min(1, toY(b.low)));
              return y2 > y1 ? (
                <rect
                  key={b.kind}
                  data-band={b.kind}
                  x="0"
                  width="100"
                  y={y1 * 100}
                  height={(y2 - y1) * 100}
                  fill={BAND_FILL[b.kind]}
                  stroke={b.kind === 'entry' ? 'var(--accent)' : 'none'}
                  strokeDasharray={b.kind === 'entry' ? '3 3' : undefined}
                  strokeWidth="1"
                  vectorEffect="non-scaling-stroke"
                />
              ) : null;
            })}
            {visible.map((l) => (
              <line
                key={`${l.kind}-${l.price}`}
                data-level={l.kind}
                x1="0"
                x2="100"
                y1={toY(l.price) * 100}
                y2={toY(l.price) * 100}
                stroke={STROKE[l.kind]}
                strokeWidth={l.kind === 'support' || l.kind === 'resistance' || l.kind === 'triad' ? 1.5 : 2}
                strokeDasharray={DASH[l.kind]}
                vectorEffect="non-scaling-stroke"
              />
            ))}
          </svg>
        )}
        {ladder?.ticks.map((t) => (
          <span key={t} className="num absolute end-1 -translate-y-1/2 text-[10px] text-fg-3" style={{ top: pct(ladder.toY(t)) }}>
            {formatNumber(t, 2)}
          </span>
        ))}
        {toY &&
          (!onImage || showOverlay) &&
          visible.map((l, i) => (
            <span
              key={`chip-${l.kind}-${l.price}`}
              className={cn('num absolute start-1 -translate-y-1/2 rounded-sm px-1 text-[10px] whitespace-nowrap leading-4 font-medium shadow-sm', CHIP[l.kind])}
              style={{ top: pct(chipY[i] ?? 0.5) }}
            >
              {l.label} {formatNumber(l.price, 2)}
            </span>
          ))}
        {toY &&
          (!onImage || showOverlay) &&
          bands
            .filter((b) => b.kind === 'entry')
            .map((b) => (
              <span
                key="entry-zone"
                className="num absolute start-1/2 -translate-x-1/2 -translate-y-1/2 rounded-sm whitespace-nowrap bg-accent px-1 text-[10px] leading-4 font-medium text-accent-fg shadow-sm"
                style={{
                  top: pct(Math.max(0.02, Math.min(0.98, (toY(b.low) + toY(b.high)) / 2))),
                }}
              >
                {r.idea?.action === 'wait' ? tr('Zone to watch') : tr('Entry zone')}
                <span className="hidden sm:inline">
                  {' '}
                  {formatNumber(b.low, 2)} – {formatNumber(b.high, 2)}
                </span>
              </span>
            ))}
        {(!onImage || showOverlay) && (trend || r.patterns.length > 0) && (
          <div className="absolute top-1 end-1 flex max-w-[70%] flex-wrap justify-end gap-1">
            {trend && (
              <span className={cn('inline-flex items-center gap-0.5 rounded-sm px-1.5 text-[11px] leading-5 font-medium shadow-sm', trend.tone)}>
                <trend.icon className="size-3.5" aria-hidden="true" />
                {tr(trend.text)}
                {r.trendStrength !== null && ` · ${formatPercent(r.trendStrength)}`}
              </span>
            )}
            {r.patterns.map((p) => (
              <span key={p.name} dir="auto" className="rounded-sm bg-surface/90 px-1.5 text-[11px] leading-5 text-fg shadow-sm">
                {p.name}
              </span>
            ))}
          </div>
        )}
      </div>
      <figcaption className="text-xs text-fg-3">
        {note}{' '}
        {r.engine
          ? tr('The levels and the zone are computed by the platform’s rule-based engine from real candles and drawn where the model read the price axis. Not a trading signal.')
          : tr('The levels and the entry zone are the model’s own reading of the image, not a trading signal.')}
        {r.triad &&
          tr(' Dotted lines are TRIAD’s own levels (demo / forward test){0}.', [r.triad.verdict === 'SIGNAL' ? tr(', and the solid TRIAD line is the level whose close-through triggers its signal') : ''])}
        {levels.length === 0 && bands.length === 0 && tr(' The model gave no price levels for this image; analyse it again or crop it closer to the price axis.')}
        {outside.length > 0 && tr(' Outside the visible area: {0}.', [outside.map((l) => `${l.label} ${formatNumber(l.price, 2)}`).join(', ')])}
      </figcaption>
    </figure>
  );
}
