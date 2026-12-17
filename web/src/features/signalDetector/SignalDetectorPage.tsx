import { AlertTriangle, CheckCircle2, Info, Radio, ScanSearch, ShieldAlert } from 'lucide-react';
import { useId, useState, type ReactNode } from 'react';
import { useServices } from '@/app/contexts';
import { Badge, type BadgeTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Field, FormError, Textarea } from '@/components/ui/Form';
import { Page, PageHeader, Panel } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { EmptyState } from '@/components/ui/StateViews';
import {
  auditSignal,
  PIPS_PER_USD,
  POINTS_PER_USD,
  RULES,
  samplePresets,
  SIGNAL_MAX_CHARS,
  VERDICT_TEXT,
  type SamplePreset,
  type SignalAudit,
  type SignalFlagSeverity,
  type SignalVerdict,
} from '@/domain/signalDetector';
import { useLiveQuotes } from '@/hooks/useMarketData';
import { usePageTitle } from '@/hooks/usePageTitle';
import { cn } from '@/lib/cn';
import { userMessage } from '@/services/errors';
import type { SignalExtractionResult } from '@/services/types';

type Lang = 'en' | 'ar';

const VERDICT_STYLE: Record<SignalVerdict, { tone: BadgeTone; bar: string; icon: typeof CheckCircle2 }> = {
  PROFESSIONAL_SETUP: { tone: 'up', bar: 'bg-up', icon: CheckCircle2 },
  HIGH_RISK_CAUTION: { tone: 'warning', bar: 'bg-warning', icon: AlertTriangle },
  LIKELY_BS_TRAP: { tone: 'down', bar: 'bg-down', icon: ShieldAlert },
};

const SEVERITY_STYLE: Record<SignalFlagSeverity, { tone: BadgeTone; card: string; label: { en: string; ar: string } }> = {
  critical: { tone: 'down', card: 'border-down/45 bg-down-soft text-fg', label: { en: 'Critical', ar: 'حرج' } },
  high: { tone: 'down', card: 'border-down/35 bg-down-soft text-fg', label: { en: 'High risk', ar: 'مخاطرة عالية' } },
  warning: { tone: 'warning', card: 'border-warning/40 bg-inset text-fg', label: { en: 'Warning', ar: 'تحذير' } },
  info: { tone: 'neutral', card: 'border-line bg-inset text-fg-2', label: { en: 'Note', ar: 'ملاحظة' } },
};

const T = {
  en: {
    result: 'Audit result',
    score: 'Credibility score',
    rr: 'Risk vs. reward (first target)',
    risk: 'Risk (SL)',
    reward: 'Reward (TP1)',
    sl: 'Stop loss',
    tp1: 'First target',
    ratio: 'Risk : Reward',
    deviation: 'Entry vs. live XAU/USD',
    livePill: 'Live XAU/USD',
    flags: 'Red flags',
    noFlags: 'No red flags detected.',
    explanation: 'Grounded explanation',
    extracted: 'Structured extraction (Stage 1)',
    disclaimer: 'Educational risk analysis only, not financial advice.',
    points: 'pts',
    na: 'Not available',
  },
  ar: {
    result: 'نتيجة التدقيق',
    score: 'درجة المصداقية',
    rr: 'المخاطرة مقابل العائد (الهدف الأول)',
    risk: 'المخاطرة (SL)',
    reward: 'العائد (TP1)',
    sl: 'وقف الخسارة',
    tp1: 'الهدف الأول',
    ratio: 'المخاطرة : العائد',
    deviation: 'الدخول مقابل XAU/USD',
    livePill: 'سعر XAU/USD الحالي',
    flags: 'علامات التحذير',
    noFlags: 'لم تُكتشف أي علامات تحذير.',
    explanation: 'الشرح المبني على الأرقام',
    extracted: 'ما قُرئ من الرسالة (المرحلة 1)',
    disclaimer: 'تحليل تعليمي للمخاطر فقط وليس نصيحة مالية.',
    points: 'نقطة',
    na: 'غير متاح',
  },
} as const;

const fmt = (v: number, digits = 2) => v.toLocaleString('en-US', { minimumFractionDigits: digits, maximumFractionDigits: digits });

/**
 * Signal BS detector (كشف التوصيات الوهمية والمضللة):
 * Paste a Telegram signal and audit its risk arithmetic against live XAU/USD.
 * Stage 1 (extraction) is handled by the service (LLM + Zod + grounding in api mode,
 * deterministic parser in demo mode); Stage 2 (audit) is pure TypeScript arithmetic.
 */
export function SignalDetectorPage() {
  usePageTitle('Signal BS Detector');
  const services = useServices();
  const { quotes, status: quoteStatus } = useLiveQuotes();
  const live = quotes.get('XAUUSD')?.price ?? null;
  // Quick-test presets are anchored to the live XAU/USD price so stale-entry checks stay accurate.
  const waitingForPrice = live === null && quoteStatus === 'loading';
  const samples = samplePresets(live);
  const [text, setText] = useState('');
  const [lang, setLang] = useState<Lang>('en');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<{ read: SignalExtractionResult; audit: SignalAudit } | null>(null);
  const trimmed = text.trim();
  const tooLong = trimmed.length > SIGNAL_MAX_CHARS;

  const analyse = async (message: string) => {
    const m = message.trim();
    if (!m || m.length > SIGNAL_MAX_CHARS) return;
    setBusy(true);
    setError(null);
    try {
      const read = await services.signalDetector.extract(m);
      setResult({ read, audit: auditSignal(read.extraction, live) });
    } catch (e) {
      setError(userMessage(e));
    } finally {
      setBusy(false);
    }
  };

  const runSample = (key: SamplePreset) => {
    const s = samples[key];
    setText(s.text);
    void analyse(s.text);
  };

  return (
    <Page>
      <PageHeader
        eyebrow="Research · AI"
        title="Signal BS Detector"
        description="Paste a Telegram gold signal in Arabic, English, or both. Stage 1 extracts structured fields; Stage 2 audits stop-loss distance, risk-to-reward ratio, live XAU/USD deviation, and scam wording with deterministic rules. Educational risk analysis only, not financial advice."
      />
      <div className="grid gap-5 lg:grid-cols-[minmax(0,26rem)_minmax(0,1fr)]">
        <Panel
          title="Check a signal"
          meta={<span>{services.signalDetector.reader === 'model' ? 'LLM extraction (Zod + grounded) · deterministic audit' : 'Deterministic rule extraction · demo mode'}</span>}
        >
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              void analyse(text);
            }}
          >
            <Field
              label="Signal message"
              hint={`Arabic, English or both, up to ${SIGNAL_MAX_CHARS} characters. Not stored.`}
              error={tooLong ? `Keep it under ${SIGNAL_MAX_CHARS} characters.` : undefined}
            >
              {({ id, describedBy, invalid }) => (
                <Textarea
                  id={id}
                  rows={7}
                  dir="auto"
                  value={text}
                  invalid={invalid}
                  aria-describedby={describedBy}
                  placeholder={'XAUUSD BUY @ 4120\nSL: 4118\nTP1: 4126'}
                  onChange={(e) => setText(e.target.value)}
                />
              )}
            </Field>
            <FormError message={error} />
            <div className="flex flex-wrap items-center gap-2">
              <Button type="submit" variant="primary" icon={ScanSearch} loading={busy} disabled={!trimmed || tooLong}>
                Audit signal
              </Button>
            </div>
            <div role="group" aria-label="Quick tests" className="flex flex-col gap-2 border-t border-line pt-3">
              <p className="text-xs text-fg-3">Quick-test presets (anchored to live XAU/USD)</p>
              <div className="flex flex-wrap gap-2">
                {(Object.keys(samples) as SamplePreset[]).map((key) => (
                  <Button key={key} size="sm" disabled={busy || waitingForPrice} onClick={() => runSample(key)}>
                    {samples[key].label}
                  </Button>
                ))}
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2 pt-1 text-xs text-fg-3">
              <Badge tone={live !== null ? 'accent' : 'neutral'}>
                <Radio className="size-3" aria-hidden />
                {live !== null ? (
                  <bdi dir="ltr">Live XAU/USD: {fmt(live)}</bdi>
                ) : (
                  'Live XAU/USD: loading…'
                )}
              </Badge>
              <span>
                Entries &gt; {RULES.staleEntryAboveUsd}.00 USD ({RULES.staleEntryAbovePoints.toLocaleString('en-US')} pts) away are flagged.
              </span>
            </div>
          </form>
        </Panel>

        <Panel
          title="Audit result"
          actions={
            <SegmentedControl<Lang>
              label="Result language"
              value={lang}
              onChange={setLang}
              options={[
                { value: 'en', label: 'English' },
                { value: 'ar', label: 'العربية' },
              ]}
            />
          }
        >
          {result ? (
            <Result read={result.read} audit={result.audit} lang={lang} />
          ) : (
            <EmptyState icon={ScanSearch} title="No signal audited yet" description="Paste a Telegram signal or click a quick-test preset to run the audit." />
          )}
        </Panel>
      </div>
      <RulesTable />
    </Page>
  );
}

function Result({ read, audit, lang }: { read: SignalExtractionResult; audit: SignalAudit; lang: Lang }) {
  const t = T[lang];
  const v = VERDICT_STYLE[audit.verdict];
  const Icon = v.icon;
  const m = audit.metrics;
  const e = audit.extraction;
  const scoreId = useId();
  const isStale = m.livePriceDeviation !== null && Math.abs(m.livePriceDeviation) > RULES.staleEntryAboveUsd;

  return (
    <div lang={lang} dir={lang === 'ar' ? 'rtl' : 'ltr'} className="flex flex-col gap-5">
      <div className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <span id={scoreId} className="text-sm font-medium text-fg">
            {t.score}
          </span>
          <Badge tone={v.tone}>
            <Icon className="size-3.5" aria-hidden />
            {VERDICT_TEXT[audit.verdict][lang]}
          </Badge>
        </div>
        <div
          role="meter"
          aria-labelledby={scoreId}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={audit.credibilityScore}
          aria-valuetext={`${audit.credibilityScore} / 100`}
          className="h-3 w-full overflow-hidden rounded-full bg-inset"
        >
          <div className={cn('h-full rounded-full transition-all', v.bar)} style={{ width: `${audit.credibilityScore}%` }} />
        </div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="num text-2xl font-semibold text-fg" aria-hidden>
            <bdi dir="ltr">
              {audit.credibilityScore}
              <span className="text-sm font-normal text-fg-3"> / 100</span>
            </bdi>
          </p>
          {m.livePrice !== null && (
            <Badge tone={isStale ? 'warning' : 'neutral'}>
              <Radio className="size-3" aria-hidden />
              <span>{t.livePill}:</span>
              <bdi dir="ltr" className="num">
                {fmt(m.livePrice)}
                {m.livePriceDeviation !== null ? ` (${m.livePriceDeviation > 0 ? '+' : ''}${fmt(m.livePriceDeviation)} USD)` : ''}
              </bdi>
            </Badge>
          )}
        </div>
      </div>

      <RiskRewardBar audit={audit} lang={lang} />

      <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <Metric label={t.sl} value={m.slPoints !== null ? `${fmt(m.slPoints, 0)} ${t.points}` : t.na} />
        <Metric label={t.tp1} value={m.tp1Points !== null ? `${fmt(m.tp1Points, 0)} ${t.points}` : t.na} />
        <Metric label={t.ratio} value={m.riskRewardFormatted !== null ? <bdi dir="ltr">{m.riskRewardFormatted}</bdi> : t.na} />
        <Metric
          label={t.deviation}
          value={
            m.livePriceDeviation !== null ? (
              <bdi dir="ltr">{`${m.livePriceDeviation > 0 ? '+' : ''}${fmt(m.livePriceDeviation)} USD`}</bdi>
            ) : (
              t.na
            )
          }
        />
      </dl>

      <section aria-label={t.flags} className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold text-fg">{t.flags}</h3>
        {audit.flags.length === 0 ? (
          <p className="text-sm text-fg-2">{t.noFlags}</p>
        ) : (
          <ul className="flex flex-col gap-2">
            {audit.flags.map((f, i) => {
              const style = SEVERITY_STYLE[f.severity];
              return (
                <li key={`${f.code}-${i}`} className={cn('flex items-start justify-between gap-3 rounded-md border px-3 py-2.5 text-sm', style.card)}>
                  <div className="flex flex-col gap-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone={style.tone}>{style.label[lang]}</Badge>
                      <span className="font-semibold text-fg">{f.title[lang]}</span>
                    </div>
                    <p className="text-fg-2">{f[lang]}</p>
                  </div>
                  {f.penalty > 0 && (
                    <bdi dir="ltr" className="num shrink-0 font-semibold text-down">
                      -{f.penalty}
                    </bdi>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section aria-label={t.explanation} className="flex flex-col gap-1">
        <h3 className="text-sm font-semibold text-fg">{t.explanation}</h3>
        <p className="text-sm leading-relaxed text-fg-2">{audit.explanation[lang]}</p>
      </section>

      <p className="flex items-center gap-2 rounded-md border border-line bg-inset px-3 py-2 text-xs text-fg-2">
        <Info className="size-3.5 shrink-0 text-fg-3" aria-hidden />
        <span>{t.disclaimer}</span>
      </p>

      <details className="rounded-md border border-line px-3 py-2 text-sm" dir="ltr" lang="en">
        <summary className="cursor-pointer font-medium text-fg">{T.en.extracted}</summary>
        <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-fg-2">
          <dt>Symbol</dt>
          <dd>{e.symbol ?? '–'}</dd>
          <dt>Direction</dt>
          <dd>{e.direction}</dd>
          <dt>Entry</dt>
          <dd className="num">{e.entry_price !== null ? fmt(e.entry_price) : e.entry_zone ? `${fmt(e.entry_zone[0])} to ${fmt(e.entry_zone[1])}` : '–'}</dd>
          <dt>Stop loss</dt>
          <dd className="num">{e.stop_loss !== null ? fmt(e.stop_loss) : e.has_open_or_trailing_sl ? 'open or trailing' : '–'}</dd>
          <dt>Targets</dt>
          <dd className="num">{e.take_profits.length ? e.take_profits.map((x) => fmt(x)).join(', ') : '–'}</dd>
          <dt>Hype wording</dt>
          <dd dir="auto">{e.hype_phrases.length ? e.hype_phrases.join(', ') : '–'}</dd>
          <dt>Pure advertisement</dt>
          <dd>{e.is_pure_advertisement ? 'yes' : 'no'}</dd>
        </dl>
        <p className="mt-2 text-xs text-fg-3">
          {read.method === 'model' ? `Read by the AI model (${read.model ?? 'model'}); validated by Zod and grounded in the message.` : 'Read by the built-in rule parser.'}
          {read.note ? ` ${read.note}` : ''} Scale: 1.00 USD = {POINTS_PER_USD} points ({PIPS_PER_USD} pips).
        </p>
      </details>
    </div>
  );
}

function Metric({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5 rounded-md border border-line px-3 py-2">
      <dt className="text-xs text-fg-3">{label}</dt>
      <dd className="num text-sm font-semibold text-fg">{value}</dd>
    </div>
  );
}

/** Visual comparison of SL points vs TP1 points on a shared scale so traps (like 800 vs 15) stand out immediately. */
function RiskRewardBar({ audit, lang }: { audit: SignalAudit; lang: Lang }) {
  const t = T[lang];
  const { slPoints, tp1Points, riskRewardFormatted } = audit.metrics;
  if (slPoints === null || tp1Points === null) return null;
  const max = Math.max(slPoints, tp1Points, 1);
  const rows = [
    { label: t.risk, value: slPoints, cls: 'bg-down' },
    { label: t.reward, value: tp1Points, cls: 'bg-up' },
  ];
  return (
    <figure className="flex flex-col gap-2">
      <figcaption className="flex flex-wrap items-center justify-between gap-2 text-sm font-medium text-fg">
        <span>{t.rr}</span>
        {riskRewardFormatted && (
          <bdi dir="ltr" className="num text-xs text-fg-2">
            {riskRewardFormatted}
          </bdi>
        )}
      </figcaption>
      {rows.map((r) => (
        <div key={r.label} className="grid grid-cols-[6.5rem_1fr_5.5rem] items-center gap-2 text-xs">
          <span className="text-fg-2">{r.label}</span>
          <div className="h-2.5 overflow-hidden rounded-full bg-inset" aria-hidden>
            <div className={cn('h-full rounded-full', r.value > 0 && 'min-w-1', r.cls)} style={{ width: `${(r.value / max) * 100}%` }} />
          </div>
          <span className="num text-end text-fg">
            {fmt(r.value, 0)} {t.points}
          </span>
        </div>
      ))}
    </figure>
  );
}

function RulesTable() {
  const rows: [string, string][] = [
    ['Missing, open, or trailing stop loss', `-${RULES.missingStopLoss}`],
    ['Inverted levels (SL or TP on wrong side of entry)', `-${RULES.invertedLevels}`],
    ['Poor risk-to-reward trap (ratio below 1 : 1.00)', `-${RULES.rrTrap}`],
    [`Artificially wide stop loss (> ${RULES.wideStopLossAbovePoints} points / 5.00 USD)`, `-${RULES.wideStopLoss}`],
    [`Stale entry (> ${RULES.staleEntryAboveUsd}.00 USD / ${RULES.staleEntryAbovePoints.toLocaleString('en-US')} pts from live XAU/USD)`, `-${RULES.staleEntry}`],
    [`Each hype or scam phrase (capped at -${RULES.hypePhraseMax})`, `-${RULES.hypePhrase}`],
    ['Pure promotional advertisement', `-${RULES.pureAdvertisement}`],
  ];
  return (
    <Panel title="How the score is computed" meta={<span>Starts at 100 · pure TypeScript rules · no AI math</span>}>
      <div className="flex flex-col gap-3 text-sm text-fg-2">
        <table className="w-full max-w-2xl text-start">
          <caption className="sr-only">Audit rules and point deductions</caption>
          <thead>
            <tr className="border-b border-line text-xs text-fg-3">
              <th scope="col" className="py-1 text-start font-medium">
                Rule
              </th>
              <th scope="col" className="py-1 text-end font-medium">
                Points
              </th>
            </tr>
          </thead>
          <tbody>
            {rows.map(([rule, pts]) => (
              <tr key={rule} className="border-b border-line last:border-0">
                <td className="py-1.5">{rule}</td>
                <td className="num py-1.5 text-end text-fg">{pts}</td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="text-xs text-fg-3">
          Verdict: {RULES.professionalFrom}–100 is a professional setup; {RULES.highRiskFrom}–{RULES.professionalFrom - 1} is high risk / caution; below {RULES.highRiskFrom} is likely a misleading trap. XAU/USD scale: 1.00 USD = {POINTS_PER_USD} points ({PIPS_PER_USD} pips).
        </p>
      </div>
    </Panel>
  );
}
