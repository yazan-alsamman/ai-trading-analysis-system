import { Ban, Clock, Scale, ScanSearch, TriangleAlert } from 'lucide-react';
import { useRef, useState, type CSSProperties } from 'react';
import { DirectionBadge } from '@/components/ui/Market';
import { SourceTag } from '@/components/ui/SourceTag';
import { getInstrument } from '@/domain/instruments';
import { cn } from '@/lib/cn';
import { formatDateTime, formatMoney, formatRiskReward } from '@/lib/format';
import { CinematicVideo } from '@/motion/CinematicVideo';
import { Reveal, RevealText } from '@/motion/Reveal';
import { useInView } from '@/motion/runtime';
import { FOOTAGE } from '../media';
import { buildShowcase, SHOWCASE_SYMBOL, SHOWCASE_TIMEFRAME } from '../showcase';

const DEFINITIONS = [
  ['Closed signal', 'It ended at its target, at its stop or when its time ran out.'],
  ['Win rate', 'Signals that ended in profit, divided by all closed signals.'],
  ['Result in R', 'Profit or loss measured in units of risk: −1R is a full stop.'],
] as const;

const NEVER = ['Win-rate or profit promises', 'Testimonials or member counts', 'Past tests presented as live results', 'Winners without the losers'];

export function EvidenceSection() {
  const s = buildShowcase();
  const inst = getInstrument(SHOWCASE_SYMBOL);
  const o = s.opportunity;
  const [view, setView] = useState<'summary' | 'evidence'>('evidence');
  const facetsRef = useRef<HTMLDivElement>(null);
  const facetsIn = useInView(facetsRef);
  const top = [...o.factors].sort((a, b) => b.contribution - a.contribution)[0];

  const facets = [
    { icon: ScanSearch, title: 'Reasons', text: `${o.factors.length} factors, the strongest: “${top?.label ?? '—'}”.` },
    { icon: Clock, title: 'Time', text: `${formatDateTime(o.generatedAt, 'UTC')} UTC. An old signal is never shown as new.` },
    { icon: TriangleAlert, title: 'What cancels it', text: `${s.invalidation[0]?.title ?? 'Price reaching the stop'}.` },
    { icon: Scale, title: 'Your money', text: `At $25,000 and 1 % risk: ${formatMoney(s.risk.monetaryRisk, 'USD')} lost if the stop is hit.` },
  ];

  return (
    <section id="methodology" data-section aria-labelledby="evidence-title" className="relative isolate overflow-hidden border-b border-line">
      {/* Footage: notes being written by hand — the method, not a result. */}
      <div aria-hidden className="footage-band footage-dim pointer-events-none absolute inset-x-0 top-0 -z-10 h-[620px]">
        <CinematicVideo {...FOOTAGE.method} />
        <div className="footage-veil absolute inset-0" />
        <div className="absolute inset-0 bg-gradient-to-r from-canvas via-canvas/85 to-canvas/10" />
      </div>
      <div className="mx-auto max-w-[1240px] px-5 py-24 sm:px-8">
        <p className="eyebrow mb-3">08 · Results &amp; method</p>
        <RevealText as="h2" id="evidence-title" className="display max-w-3xl text-d3 text-fg sm:text-d2" lines={['Don’t trust a signal.', <em key="e">Inspect it.</em>]} />
        <Reveal as="p" delay={150} className="mt-4 max-w-2xl text-md text-fg-2">
          Every signal opens into what is behind it: why it appeared, when, what cancels it and what it means for your money.
        </Reveal>

        {/* Sequence D: summary → evidence */}
        <div className="mt-12 flex flex-col items-center">
          <div role="tablist" aria-label="Level of detail" className="inline-flex rounded-full border border-line bg-surface p-1">
            {(['summary', 'evidence'] as const).map((v) => (
              <button
                key={v}
                type="button"
                role="tab"
                aria-selected={view === v}
                onClick={() => setView(v)}
                className={cn('h-8 rounded-full px-4 text-sm font-medium capitalize transition-colors duration-150', view === v ? 'bg-primary text-primary-fg' : 'text-fg-2 hover:text-fg')}
              >
                {v === 'evidence' ? 'details' : v}
              </button>
            ))}
          </div>

          <Reveal variant="scale" className="relative z-[1] mt-8 w-full max-w-md rounded-2xl border border-line-strong bg-surface p-5 shadow-float">
            <div className="flex items-center gap-2">
              <span className="font-semibold text-fg">{inst.display}</span>
              <span className="num text-xs text-fg-3">{SHOWCASE_TIMEFRAME}</span>
              <DirectionBadge direction={o.direction} />
              <SourceTag kind="demo" className="ml-auto" />
            </div>
            <p className="mt-3 flex items-baseline gap-2">
              <span className="num text-d3 leading-none text-fg">{formatRiskReward(o.riskReward)}</span>
              <span className="text-sm text-fg-2">reward : risk</span>
            </p>
          </Reveal>

          <div ref={facetsRef} className="relative w-full" data-play={facetsIn && view === 'evidence'}>
            {/* Connectors from the summary card to each facet */}
            <svg aria-hidden viewBox="0 0 1200 60" preserveAspectRatio="none" className={cn('hidden h-14 w-full transition-opacity duration-300 lg:block', view === 'summary' && 'opacity-0')}>
              {[150, 450, 750, 1050].map((xEnd, i) => (
                <path
                  key={xEnd}
                  d={`M600 0 C600 30, ${xEnd} 30, ${xEnd} 60`}
                  fill="none"
                  pathLength={1}
                  vectorEffect="non-scaling-stroke"
                  className="m-draw stroke-line-strong"
                  strokeWidth="1"
                  style={{ '--at': `${i * 70}ms`, '--dur': '700ms', '--len': 1 } as CSSProperties}
                />
              ))}
            </svg>
            <div className={cn('accordion-panel mt-6 lg:mt-0')} data-open={view === 'evidence'}>
              <div>
                <ul className="grid grid-cols-[minmax(0,1fr)] gap-3 sm:grid-cols-2 lg:grid-cols-4" aria-label="Evidence behind the result">
                  {facets.map((f, i) => (
                    <li key={f.title} className="m-in flex flex-col gap-2 rounded-xl border border-line bg-surface p-4" style={{ '--at': `${250 + i * 80}ms` } as CSSProperties}>
                      <f.icon aria-hidden className="size-4 text-accent" />
                      <span className="text-sm font-medium text-fg">{f.title}</span>
                      <span className="text-xs leading-5 text-fg-2">{f.text}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </div>
        </div>

        {/* Methodology */}
        <div className="mt-20 grid grid-cols-[minmax(0,1fr)] gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
          <Reveal className="rounded-2xl border border-line bg-surface p-6">
            <p className="text-md font-semibold text-fg">How results are counted</p>
            <p className="mt-2 rounded-lg border border-dashed border-demo/50 bg-demo-soft px-3 py-2 text-sm text-fg-2">
              <strong className="font-semibold text-fg">No verified live results exist yet.</strong> The signal engine is still being tested on a demo account.
            </p>
            <dl className="mt-5 flex flex-col gap-3">
              {DEFINITIONS.map(([term, def]) => (
                <div key={term}>
                  <dt className="text-sm font-medium text-fg">{term}</dt>
                  <dd className="text-xs text-fg-2">{def}</dd>
                </div>
              ))}
            </dl>
          </Reveal>

            <Reveal delay={180} className="rounded-2xl border border-line bg-surface p-6">
              <p className="text-md font-semibold text-fg">What we will not show you</p>
              <ul className="mt-3 grid grid-cols-[minmax(0,1fr)] gap-2 sm:grid-cols-2">
                {NEVER.map((n) => (
                  <li key={n} className="flex gap-2 text-sm text-fg-2">
                    <Ban aria-hidden className="mt-0.5 size-4 shrink-0 text-fg-3" /> {n}
                  </li>
                ))}
              </ul>
            </Reveal>
        </div>
      </div>
    </section>
  );
}
