import { AlertTriangle, Bot, CandlestickChart, Check, ChevronDown, Copy, Lock, ShieldCheck } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router';
import { usePreferences, useToast } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import type { ApexSetup, ApexTpChoice } from '@/domain/apex';
import { isInstrumentSymbol } from '@/domain/instruments';
import { cn } from '@/lib/cn';
import { formatDateTime, formatMoney, formatNumber, formatR } from '@/lib/format';
import { fitText, stateText, strategyTitle, updateText, type UiLang } from './apexText';
import { Num, SideBadge } from './apexUi';
import { FIT_TONE, STATE_TONE } from './tones';
import { cleanFactorLabel, computeLiveTradeMetrics, formatMt5CopyText, type EntryStatus } from './tradeMetrics';

function Figure({
  label,
  children,
  hint,
  copyValue,
  onCopy,
}: {
  label: string;
  children: ReactNode;
  hint?: ReactNode;
  copyValue?: string | null;
  onCopy?: (value: string) => void;
}) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-fg-3">{label}</dt>
      <dd className="mt-0.5 text-base font-semibold text-fg">
        {copyValue && onCopy ? (
          <button
            type="button"
            onClick={() => onCopy(copyValue)}
            title={copyValue}
            className="inline-flex items-center gap-1 rounded-sm text-start transition-colors hover:text-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            {children}
          </button>
        ) : (
          children
        )}
      </dd>
      {hint && <dd className="text-xs text-fg-3">{hint}</dd>}
    </div>
  );
}

const price = (v: number | null | undefined) => (v == null ? '—' : formatNumber(v, 2));

const LIFECYCLE_STEPS = [
  { key: 'signalled', ar: 'إشارة', en: 'Signal' },
  { key: 'open', ar: 'مفتوحة', en: 'Open' },
  { key: 'partial_be', ar: 'TP1 + تعادل', en: 'TP1 + BE' },
  { key: 'trailing', ar: 'وقف متحرك', en: 'Trailing' },
] as const;

function lifecycleIndex(state: string): number {
  const s = state.toLowerCase();
  if (s === 'trailing') return 3;
  if (s === 'partial_be') return 2;
  if (s === 'open') return 1;
  return 0;
}

function entryStatusMeta(status: EntryStatus, driftUsd: number, lang: UiLang): { tone: 'up' | 'warning' | 'info'; text: string } {
  const ar = lang === 'ar';
  const dist = `$${formatNumber(Math.abs(driftUsd), 2)}`;
  if (status === 'near') {
    return { tone: 'up', text: ar ? 'قريب من الدخول' : 'Near entry' };
  }
  if (status === 'extended') {
    return {
      tone: 'warning',
      text: ar ? `تحرّك ${dist} عن الدخول — انتبه للدخول المتأخر` : `Moved ${dist} past entry — watch late entry`,
    };
  }
  return {
    tone: 'info',
    text: ar ? `السعر أفضل من الدخول بـ ${dist}` : `${dist} better than entry`,
  };
}

/** One open signal: live P&L, progress bar, stop journey, MT5 copy, with reasons and history folded below. */
export function SetupCard({
  setup,
  lang,
  timeZone,
  livePrice = null,
  onAsk,
}: {
  setup: ApexSetup;
  lang: UiLang;
  timeZone: string;
  livePrice?: number | null;
  onAsk: (setup: ApexSetup) => void;
}) {
  const ar = lang === 'ar';
  const navigate = useNavigate();
  const { updateWorkspace } = usePreferences();
  const { notify } = useToast();
  const plan = setup.personal_plan;
  const [tpChoice, setTpChoice] = useState<ApexTpChoice>(plan?.recommended_tp_choice ?? setup.multi_tp?.official_choice ?? 'balanced');
  const [copiedAll, setCopiedAll] = useState(false);
  const title = strategyTitle(setup.pillar, lang);
  const symbol = setup.symbol;

  const metrics = computeLiveTradeMetrics(setup, livePrice, tpChoice);

  const copyText = async (text: string, message: string, markAll = false) => {
    try {
      await navigator.clipboard.writeText(text);
      if (markAll) {
        setCopiedAll(true);
        window.setTimeout(() => setCopiedAll(false), 1800);
      }
      notify(message, 'success');
    } catch {
      notify(ar ? 'تعذّر النسخ في هذا المتصفح.' : 'Could not copy to clipboard.', 'warning');
    }
  };

  const floatingPositive = (metrics.floatingR ?? 0) > 0;
  const floatingNegative = (metrics.floatingR ?? 0) < 0;

  const header = (
    <div className="flex flex-wrap items-center gap-2">
      <SideBadge direction={setup.direction} lang={lang} />
      <strong className="text-base text-fg">{symbol}</strong>
      <span className="text-sm text-fg-2">{title}</span>
      {!setup.locked && <Badge tone={STATE_TONE[setup.state] ?? 'neutral'}>{stateText(setup.state, lang)}</Badge>}
      {!setup.locked && metrics.floatingR != null && (
        <Badge tone={floatingPositive ? 'up' : floatingNegative ? 'down' : 'neutral'}>
          {ar ? 'عائم ' : 'Live '}
          <Num>{formatR(metrics.floatingR)}</Num>
          {metrics.floatingUsd != null && (
            <>
              {' · '}
              <Num>{formatMoney(metrics.floatingUsd, 'USD', { signed: true })}</Num>
            </>
          )}
        </Badge>
      )}
      <span className="ms-auto text-xs text-fg-3">
        <Num>{formatDateTime(Date.parse(setup.opened_at ?? setup.created_at), timeZone)}</Num>
      </span>
    </div>
  );

  if (setup.locked)
    return (
      <article className="flex flex-col gap-2 rounded-xl border border-line bg-surface p-4">
        {header}
        <p className="flex items-center gap-1.5 text-sm text-fg-2">
          <Lock aria-hidden className="size-3.5 text-warning" />
          {ar ? 'الدخول والوقف والأهداف للمشتركين.' : 'Entry, stop and targets are for subscribers.'}
        </p>
      </article>
    );

  const target = setup.multi_tp?.options?.[tpChoice];
  const explanation = ar ? setup.explanation_ar : setup.explanation_en;
  const warnings = (ar ? plan?.warnings_ar : plan?.warnings_en) ?? [];
  const positiveFactors = (setup.shap_why?.top_positive ?? [])
    .slice(0, 4)
    .map((f) => ({ key: f.feature, label: cleanFactorLabel(f, lang) }))
    .filter((f): f is { key: string; label: string } => f.label !== null);
  const negativeFactors = (setup.shap_why?.top_negative ?? [])
    .slice(0, 3)
    .map((f) => ({ key: f.feature, label: cleanFactorLabel(f, lang) }))
    .filter((f): f is { key: string; label: string } => f.label !== null);
  const timeline = [...setup.updates].sort((a, b) => Date.parse(a.ts) - Date.parse(b.ts));
  const stepIdx = lifecycleIndex(setup.state);
  const driftBadge =
    metrics.entryStatus && metrics.entryDriftUsd != null ? entryStatusMeta(metrics.entryStatus, metrics.entryDriftUsd, lang) : null;

  const openOnChart = () => {
    if (!isInstrumentSymbol(symbol)) return;
    updateWorkspace({ symbol });
    navigate(`/workspace?symbol=${encodeURIComponent(symbol)}&setup=${encodeURIComponent(setup.setup_id)}`);
  };

  return (
    <article className="flex flex-col gap-4 rounded-xl border border-line bg-surface p-4">
      <div className="flex flex-col gap-2">
        {header}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <ol aria-label={ar ? 'مراحل الصفقة' : 'Trade stages'} className="flex flex-wrap items-center gap-1.5">
            {LIFECYCLE_STEPS.map((st, idx) => {
              const reached = idx <= stepIdx;
              const active = idx === stepIdx;
              return (
                <li key={st.key} className="inline-flex items-center gap-1.5">
                  <span
                    className={cn(
                      'inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium',
                      active
                        ? 'bg-accent/15 text-accent ring-1 ring-accent/40'
                        : reached
                          ? 'bg-inset text-fg-2'
                          : 'text-fg-3 opacity-60',
                    )}
                  >
                    {ar ? st.ar : st.en}
                  </span>
                  {idx < LIFECYCLE_STEPS.length - 1 && <span aria-hidden className="text-fg-3">›</span>}
                </li>
              );
            })}
          </ol>
          {driftBadge && (
            <Badge tone={driftBadge.tone} className="ms-auto">
              {driftBadge.text}
            </Badge>
          )}
        </div>
      </div>

      {/* Live SL -> Entry -> Current -> TP1 -> TP2 visual progress track */}
      {metrics.progress && (
        <div className="flex flex-col gap-1.5 rounded-lg border border-line bg-inset/60 px-3 py-2.5">
          <div className="flex items-center justify-between text-[11px] text-fg-3">
            <span>
              {ar ? 'الوقف' : 'SL'} <Num className="font-medium text-down">{price(setup.current_sl)}</Num>
            </span>
            {metrics.livePrice != null && (
              <span>
                {ar ? 'السعر الآن' : 'Now'} <Num className="font-semibold text-fg">{price(metrics.livePrice)}</Num>
              </span>
            )}
            <span>
              {metrics.tp2Price != null ? (ar ? 'الهدف الثاني' : 'TP2') : ar ? 'الهدف الأول' : 'TP1'}{' '}
              <Num className="font-medium text-up">{price(metrics.tp2Price ?? metrics.tp1Price)}</Num>
            </span>
          </div>
          <div dir="ltr" className="relative h-2 w-full rounded-full bg-hover" aria-hidden>
            {/* Entry anchor tick */}
            <span
              className="absolute top-0 bottom-0 w-0.5 bg-fg-3"
              style={{ left: `${metrics.progress.entryPct}%` }}
            />
            {/* TP1 marker tick when TP2 exists */}
            {metrics.progress.tp2Pct != null && (
              <span
                className="absolute top-0 bottom-0 w-0.5 bg-up/70"
                style={{ left: `${metrics.progress.tp1Pct}%` }}
              />
            )}
            {/* Active fill between Entry and Current Price */}
            {metrics.progress.currentPct != null && (
              <>
                <span
                  className={cn(
                    'absolute top-0 bottom-0 rounded-full',
                    metrics.progress.currentPct >= metrics.progress.entryPct ? 'bg-up/75' : 'bg-down/75',
                  )}
                  style={{
                    left: `${Math.min(metrics.progress.entryPct, metrics.progress.currentPct)}%`,
                    width: `${Math.max(1.5, Math.abs(metrics.progress.currentPct - metrics.progress.entryPct))}%`,
                  }}
                />
                <span
                  className={cn(
                    'absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-surface shadow-sm',
                    metrics.progress.currentPct >= metrics.progress.entryPct ? 'bg-up' : 'bg-down',
                  )}
                  style={{ left: `${metrics.progress.currentPct}%` }}
                />
              </>
            )}
          </div>
        </div>
      )}

      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3 lg:grid-cols-5">
        <Figure
          label={ar ? 'الدخول' : 'Entry'}
          copyValue={setup.entry_price != null ? formatNumber(setup.entry_price, 2) : null}
          onCopy={(v) => void copyText(v, ar ? `تم نسخ الدخول: ${v}` : `Copied entry: ${v}`)}
          hint={setup.sl_taper_applied ? (ar ? 'تخفيف حجم للوقف الواسع' : 'Wide-stop taper applied') : undefined}
        >
          <Num>{price(setup.entry_price)}</Num>
        </Figure>
        <Figure
          label={ar ? 'الوقف الحالي' : 'Current stop'}
          copyValue={setup.current_sl != null ? formatNumber(setup.current_sl, 2) : null}
          onCopy={(v) => void copyText(v, ar ? `تم نسخ الوقف: ${v}` : `Copied stop: ${v}`)}
          hint={
            <span className="flex flex-wrap items-center gap-1.5">
              {metrics.slMoved && setup.initial_sl != null && (
                <Num className="line-through opacity-70">{price(setup.initial_sl)}</Num>
              )}
              {metrics.isRiskFree ? (
                <span className="inline-flex items-center gap-0.5 font-medium text-up">
                  <ShieldCheck aria-hidden className="size-3" />
                  {metrics.lockedR != null && metrics.lockedR > 0.05
                    ? `${formatR(metrics.lockedR)} ${ar ? 'محجوز' : 'locked'}`
                    : ar
                      ? 'مؤمّن عند التعادل'
                      : 'Protected at BE'}
                </span>
              ) : (
                metrics.slDistUsd != null && (
                  <Num>
                    ${formatNumber(metrics.slDistUsd, 2)}
                    {metrics.slDistPct != null ? ` (${formatNumber(metrics.slDistPct, 2)}%)` : ''}
                  </Num>
                )
              )}
            </span>
          }
        >
          <Num className={metrics.isRiskFree ? 'text-up' : 'text-down'}>{price(setup.current_sl)}</Num>
        </Figure>
        <Figure
          label={ar ? 'الهدف الأول' : 'First target'}
          copyValue={metrics.tp1Price != null ? formatNumber(metrics.tp1Price, 2) : null}
          onCopy={(v) => void copyText(v, ar ? `تم نسخ الهدف الأول: ${v}` : `Copied TP1: ${v}`)}
          hint={
            <span className="flex flex-wrap gap-x-1.5">
              {metrics.tp1R != null && <Num>{formatR(metrics.tp1R)}</Num>}
              {metrics.tp1ProfitUsd != null && <Num className="text-up">≈ {formatMoney(metrics.tp1ProfitUsd, 'USD', { signed: true })}</Num>}
              {metrics.tp2Price != null && (
                <span>
                  · {ar ? 'الثاني ' : 'TP2 '}
                  <Num>{price(metrics.tp2Price)}</Num>
                </span>
              )}
            </span>
          }
        >
          <Num className="text-up">{price(metrics.tp1Price)}</Num>
        </Figure>
        <Figure
          label={ar ? 'الحجم المناسب لحسابك' : 'Size for your account'}
          copyValue={plan ? formatNumber(plan.recommended_lots, 2) : null}
          onCopy={(v) => void copyText(v, ar ? `تم نسخ الحجم: ${v} لوت` : `Copied size: ${v} lots`)}
          hint={
            plan && (
              <span className="flex flex-col gap-0.5">
                <span>
                  {ar ? 'المخاطرة ' : 'Risk '}
                  <Num>
                    ${formatNumber(plan.effective_risk_usd, 2)} ({formatNumber(plan.effective_risk_pct, 2)}%)
                  </Num>
                </span>
                {plan.margin_required_usd > 0 && (
                  <span className={plan.margin_ok ? undefined : 'text-warning'}>
                    {ar ? 'الهامش المطلوب ' : 'Margin '}
                    <Num>${formatNumber(plan.margin_required_usd, 0)}</Num>
                  </span>
                )}
              </span>
            )
          }
        >
          {plan ? (
            <>
              <Num>{formatNumber(plan.recommended_lots, 2)}</Num> {ar ? 'لوت' : 'lots'}
            </>
          ) : (
            '—'
          )}
        </Figure>
        <Figure
          label={ar ? 'قوة الإشارة' : 'Signal strength'}
          hint={ar ? 'مقارنة بإشارات المحرك السابقة، وليست احتمال ربح' : 'Against the engine’s past signals, not a chance of profit'}
        >
          <Num>{setup.percentile_score === null ? '—' : `${formatNumber(setup.percentile_score * 100, 0)}/100`}</Num>
        </Figure>
      </dl>

      {setup.multi_tp?.options && target && (
        <div className="flex flex-wrap items-center gap-3 rounded-lg border border-line bg-inset/40 px-3 py-2 text-xs">
          <span className="font-medium text-fg-2">{ar ? 'خطة الأهداف:' : 'Target plan:'}</span>
          <SegmentedControl
            label={ar ? 'خطة الأهداف' : 'Target plan'}
            value={tpChoice}
            options={[
              { value: 'conservative', label: ar ? 'محافظة' : 'Conservative' },
              { value: 'balanced', label: ar ? 'متوازنة' : 'Balanced' },
              { value: 'runner', label: ar ? 'طويلة النفس' : 'Runner' },
            ]}
            onChange={setTpChoice}
          />
          <span className="text-fg-2">
            {ar ? 'TP1 ' : 'TP1 '}
            <Num className="font-semibold text-up">{price(target.tp1_price)}</Num>
            {target.partial_close_pct != null && (
              <span className="text-fg-3"> ({ar ? `إغلاق ${target.partial_close_pct}%` : `${target.partial_close_pct}% close`})</span>
            )}
            {target.tp2_price != null && (
              <>
                {' · '}
                {ar ? 'TP2 ' : 'TP2 '}
                <Num className="font-semibold text-up">{price(target.tp2_price)}</Num>
                {metrics.tp2ProfitUsd != null && <Num className="text-fg-3"> (≈ {formatMoney(metrics.tp2ProfitUsd, 'USD', { signed: true })})</Num>}
              </>
            )}
          </span>
        </div>
      )}

      {warnings.length > 0 && (
        <ul className="flex flex-col gap-1 rounded-lg bg-warning-soft px-3 py-2 text-sm text-fg">
          {warnings.map((w) => (
            <li key={w} className="flex items-start gap-1.5">
              <AlertTriangle aria-hidden className="mt-0.5 size-3.5 shrink-0 text-warning" />
              {w}
            </li>
          ))}
        </ul>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Button size="sm" variant="primary" icon={Bot} onClick={() => onAsk(setup)}>
          {ar ? 'اسأل عن هذه الإشارة' : 'Ask about this signal'}
        </Button>
        {isInstrumentSymbol(symbol) && (
          <Button size="sm" icon={CandlestickChart} onClick={openOnChart}>
            {ar ? 'افتح الشارت' : 'Open chart'}
          </Button>
        )}
        <Button
          size="sm"
          icon={copiedAll ? Check : Copy}
          onClick={() =>
            void copyText(
              formatMt5CopyText(setup, tpChoice, lang),
              ar ? 'تم نسخ أرقام الصفقة الجاهزة لـ MT5.' : 'Copied MT5 trade levels.',
              true,
            )
          }
        >
          {copiedAll ? (ar ? 'تم النسخ' : 'Copied') : ar ? 'نسخ لـ MT5' : 'Copy for MT5'}
        </Button>
        {plan && (
          <Badge tone={FIT_TONE[plan.fit_grade]} className="ms-auto">
            {fitText(plan.fit_grade, lang)}
          </Badge>
        )}
      </div>

      <details className="group border-t border-line pt-3">
        <summary className="flex cursor-pointer list-none items-center gap-1 text-sm text-fg-2 hover:text-fg">
          <ChevronDown aria-hidden className="size-4 transition-transform group-open:rotate-180" />
          {ar ? 'الأسباب والأهداف وتحديثات الصفقة' : 'Reasons, targets and updates'}
        </summary>
        <div className="mt-3 flex flex-col gap-4">
          {(explanation || positiveFactors.length > 0 || negativeFactors.length > 0) && (
            <section className="flex flex-col gap-2.5">
              <h3 className="text-xs font-medium text-fg-3">{ar ? 'لماذا هذه الإشارة؟' : 'Why this signal?'}</h3>
              {explanation && <p className="max-w-3xl text-sm leading-relaxed text-fg-2">{explanation}</p>}
              {(positiveFactors.length > 0 || negativeFactors.length > 0) && (
                <div className="grid gap-3 sm:grid-cols-2">
                  {positiveFactors.length > 0 && (
                    <div className="flex flex-col gap-1.5">
                      <span className="text-xs font-medium text-up">{ar ? 'عوامل داعمة في السوق' : 'Supporting market factors'}</span>
                      <ul className="flex flex-wrap gap-1.5">
                        {positiveFactors.map((f) => (
                          <li key={f.key}>
                            <Badge tone="up">{f.label}</Badge>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {negativeFactors.length > 0 && (
                    <div className="flex flex-col gap-1.5">
                      <span className="text-xs font-medium text-down">{ar ? 'نقاط تستدعي الانتباه' : 'Caution factors'}</span>
                      <ul className="flex flex-wrap gap-1.5">
                        {negativeFactors.map((f) => (
                          <li key={f.key}>
                            <Badge tone="down">{f.label}</Badge>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </section>
          )}
          {target && (ar ? target.summary_ar : target.summary_en) && (
            <section className="flex flex-col gap-1">
              <h3 className="text-xs font-medium text-fg-3">{ar ? 'تفاصيل خطة الأهداف' : 'Target plan details'}</h3>
              <p className="max-w-3xl text-sm text-fg-2">{ar ? target.summary_ar : target.summary_en}</p>
              {target.exit_by_ny && (
                <p className="text-xs text-fg-3">
                  {ar ? 'إغلاق زمني بنهاية الجلسة: ' : 'Session time exit: '}
                  <Num>{target.exit_by_ny}</Num>
                </p>
              )}
            </section>
          )}
          {timeline.length > 0 && (
            <section className="flex flex-col gap-2">
              <h3 className="text-xs font-medium text-fg-3">{ar ? 'ما حدث حتى الآن' : 'So far'}</h3>
              <ol className="flex flex-col gap-1 text-sm">
                {timeline.map((u, i) => (
                  <li key={`${u.kind}-${i}`} className="flex gap-3">
                    <Num className="shrink-0 text-xs leading-5 text-fg-3">{formatDateTime(Date.parse(u.ts), timeZone)}</Num>
                    <span className="text-fg">{updateText(u.kind, lang)}</span>
                  </li>
                ))}
              </ol>
            </section>
          )}
        </div>
      </details>
    </article>
  );
}
