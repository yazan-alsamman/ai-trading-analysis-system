import { AlertTriangle, Bot, CandlestickChart, ChevronDown, Lock } from 'lucide-react';
import { useState, type ReactNode } from 'react';
import { useNavigate } from 'react-router';
import { usePreferences } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import type { ApexSetup, ApexTpChoice } from '@/domain/apex';
import { isInstrumentSymbol } from '@/domain/instruments';
import { formatDateTime, formatNumber, formatR } from '@/lib/format';
import { fitText, stateText, strategyTitle, updateText, type UiLang } from './apexText';
import { Num, SideBadge } from './apexUi';
import { FIT_TONE, STATE_TONE } from './tones';

function Figure({ label, children, hint }: { label: string; children: ReactNode; hint?: ReactNode }) {
  return (
    <div className="min-w-0">
      <dt className="text-xs text-fg-3">{label}</dt>
      <dd className="mt-0.5 text-base font-semibold text-fg">{children}</dd>
      {hint && <dd className="text-xs text-fg-3">{hint}</dd>}
    </div>
  );
}

const price = (v: number | null | undefined) => (v == null ? '—' : formatNumber(v, 2));

/** One open signal: what to know at a glance, with the reasons and history folded below. */
export function SetupCard({ setup, lang, timeZone, onAsk }: { setup: ApexSetup; lang: UiLang; timeZone: string; onAsk: (setup: ApexSetup) => void }) {
  const ar = lang === 'ar';
  const navigate = useNavigate();
  const { updateWorkspace } = usePreferences();
  const plan = setup.personal_plan;
  const [tpChoice, setTpChoice] = useState<ApexTpChoice>(plan?.recommended_tp_choice ?? setup.multi_tp?.official_choice ?? 'balanced');
  const title = strategyTitle(setup.pillar, lang);
  const symbol = setup.symbol;

  const header = (
    <div className="flex flex-wrap items-center gap-2">
      <SideBadge direction={setup.direction} lang={lang} />
      <strong className="text-base text-fg">{symbol}</strong>
      <span className="text-sm text-fg-2">{title}</span>
      {!setup.locked && <Badge tone={STATE_TONE[setup.state] ?? 'neutral'}>{stateText(setup.state, lang)}</Badge>}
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
  const factors = [...(setup.shap_why?.top_positive ?? []).slice(0, 4), ...(setup.shap_why?.top_negative ?? []).slice(0, 2)];
  const timeline = [...setup.updates].sort((a, b) => Date.parse(a.ts) - Date.parse(b.ts));

  return (
    <article className="flex flex-col gap-4 rounded-xl border border-line bg-surface p-4">
      {header}

      <dl className="grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3 lg:grid-cols-5">
        <Figure label={ar ? 'الدخول' : 'Entry'}>
          <Num>{price(setup.entry_price)}</Num>
        </Figure>
        <Figure label={ar ? 'الوقف الحالي' : 'Current stop'}>
          <Num className="text-down">{price(setup.current_sl)}</Num>
        </Figure>
        <Figure label={ar ? 'الهدف الأول' : 'First target'} hint={target && <Num>{formatR(target.tp1_r)}</Num>}>
          <Num className="text-up">{price(target?.tp1_price ?? setup.partial_tp1_price ?? setup.tp_price)}</Num>
        </Figure>
        <Figure
          label={ar ? 'الحجم المناسب لحسابك' : 'Size for your account'}
          hint={
            plan && (
              <>
                {ar ? 'المخاطرة ' : 'Risk '}
                <Num>
                  ${formatNumber(plan.effective_risk_usd, 2)} ({formatNumber(plan.effective_risk_pct, 2)}%)
                </Num>
              </>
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
          <Button
            size="sm"
            icon={CandlestickChart}
            onClick={() => {
              updateWorkspace({ symbol });
              navigate('/workspace');
            }}
          >
            {ar ? 'افتح الشارت' : 'Open chart'}
          </Button>
        )}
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
          {(explanation || factors.length > 0) && (
            <section className="flex flex-col gap-2">
              <h3 className="text-xs font-medium text-fg-3">{ar ? 'لماذا هذه الإشارة؟' : 'Why this signal?'}</h3>
              {explanation && <p className="max-w-3xl text-sm leading-relaxed text-fg-2">{explanation}</p>}
              {factors.length > 0 && (
                <ul className="flex flex-wrap gap-1.5">
                  {factors.map((f) => (
                    <li key={f.feature}>
                      <Badge tone={f.contribution >= 0 ? 'up' : 'down'}>
                        {(ar ? f.label_ar : f.label_en) ?? f.feature.replace(/_/g, ' ')}: {f.contribution >= 0 ? (ar ? 'يدعم' : 'supports') : ar ? 'يعارض' : 'against'}
                      </Badge>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          )}
          {setup.multi_tp?.options && target && (
            <section className="flex flex-col gap-2">
              <div className="flex flex-wrap items-center gap-3">
                <h3 className="text-xs font-medium text-fg-3">{ar ? 'خطة الأهداف' : 'Target plan'}</h3>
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
              </div>
              <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-fg">
                <span>
                  {ar ? 'الأول ' : 'First '}
                  <Num className="text-up">
                    {price(target.tp1_price)} ({formatR(target.tp1_r)})
                  </Num>
                </span>
                {target.tp2_price != null && target.tp2_r != null && (
                  <span>
                    {ar ? 'الثاني ' : 'Second '}
                    <Num className="text-up">
                      {price(target.tp2_price)} ({formatR(target.tp2_r)})
                    </Num>
                  </span>
                )}
              </p>
              <p className="max-w-3xl text-sm text-fg-2">{ar ? target.summary_ar : target.summary_en}</p>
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
