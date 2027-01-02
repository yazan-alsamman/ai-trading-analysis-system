import { FlaskConical, Play, Sparkles, Wand2 } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { useServices, useToast } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { buttonClasses } from '@/components/ui/buttonClasses';
import { Field, Textarea } from '@/components/ui/Form';
import { Panel } from '@/components/ui/Panel';
import type { StrategyFromTextResult } from '@/domain/apex';
import { userMessage } from '@/services/errors';
import { useUiLang } from './useUiLang';

const EXAMPLES: readonly { ar: string; en: string; labelAr: string; labelEn: string }[] = [
  {
    labelAr: 'تقاطع EMA + RSI',
    labelEn: 'EMA cross + RSI',
    ar: 'اشترِ عندما يتقاطع EMA 20 فوق EMA 50 ويكون RSI 14 فوق 55، وبِع عند التقاطع الهابط مع RSI تحت 45',
    en: 'Buy when EMA 20 crosses above EMA 50 and RSI 14 is above 55; sell on bearish cross with RSI below 45',
  },
  {
    labelAr: 'ارتداد بولينجر',
    labelEn: 'Bollinger pullback',
    ar: 'اشترِ عند إغلاق السعر أسفل الحد السفلي لبولينجر 20 مع RSI 14 أقل من 30، وبِع عند الحد العلوي مع RSI فوق 70',
    en: 'Buy when close is below lower Bollinger Band 20 with RSI 14 under 30; sell at upper band with RSI above 70',
  },
  {
    labelAr: 'زخم MACD مع الاتجاه',
    labelEn: 'MACD trend momentum',
    ar: 'اشترِ عندما يكون السعر فوق EMA 50 ويتقاطع MACD للأعلى فوق خط الإشارة، وبِع عندما يكون السعر تحت EMA 50 ويتقاطع MACD للأسفل',
    en: 'Buy when price is above EMA 50 and MACD crosses above signal; sell below EMA 50 on bearish MACD cross',
  },
];

function summarizeDefinition(def: Record<string, unknown>, isAr: boolean): { label: string; value: string }[] {
  const rows: { label: string; value: string }[] = [];
  const indicators = Array.isArray(def.indicators)
    ? def.indicators
        .map((x) => {
          if (typeof x === 'string') return x;
          if (x && typeof x === 'object') {
            const obj = x as Record<string, unknown>;
            const name = String(obj.id ?? obj.kind ?? obj.name ?? '');
            const period = obj.period ?? obj.length;
            return period ? `${name}(${String(period)})` : name;
          }
          return '';
        })
        .filter(Boolean)
    : [];
  if (indicators.length > 0) {
    rows.push({ label: isAr ? 'المؤشرات' : 'Indicators', value: indicators.join(' · ') });
  }
  const longCond = def.entry_long ?? def.buy ?? def.long;
  const shortCond = def.entry_short ?? def.sell ?? def.short;
  if (longCond != null) {
    rows.push({
      label: isAr ? 'شروط الشراء' : 'Buy rules',
      value: Array.isArray(longCond)
        ? isAr
          ? `${longCond.length} شرط`
          : `${longCond.length} rule(s)`
        : isAr
          ? 'محدّدة وجاهزة'
          : 'Defined',
    });
  }
  if (shortCond != null) {
    rows.push({
      label: isAr ? 'شروط البيع' : 'Sell rules',
      value: Array.isArray(shortCond)
        ? isAr
          ? `${shortCond.length} شرط`
          : `${shortCond.length} rule(s)`
        : isAr
          ? 'محدّدة وجاهزة'
          : 'Defined',
    });
  }
  const tf = typeof def.timeframe === 'string' ? def.timeframe : null;
  if (tf) rows.push({ label: isAr ? 'الإطار الزمني' : 'Timeframe', value: tf });
  return rows;
}

/** Plain text → a validated custom strategy with readable rule cards and 1-click backtest launch. */
export function StrategyFromText({ onSaved }: { onSaved?: () => void }) {
  const services = useServices();
  const { notify } = useToast();
  const [lang] = useUiLang();
  const isAr = lang === 'ar';
  const [builderPrompt, setBuilderPrompt] = useState('');
  const [builderLoading, setBuilderLoading] = useState(false);
  const [builderResult, setBuilderResult] = useState<StrategyFromTextResult | null>(null);

  const runStrategyBuilder = async (saveNow: boolean) => {
    if (builderPrompt.trim().length < 5) {
      notify(isAr ? 'اكتب وصفاً أوضح للاستراتيجية.' : 'Describe your strategy rules first.', 'warning');
      return;
    }
    setBuilderLoading(true);
    try {
      const out = await services.apex.strategyFromText({ prompt: builderPrompt.trim(), save: saveNow });
      setBuilderResult(out);
      if (saveNow) onSaved?.();
      notify(
        saveNow
          ? isAr
            ? 'حُفظت في استراتيجياتك.'
            : 'Saved to your strategies.'
          : isAr
            ? 'القواعد جاهزة للمراجعة.'
            : 'The rules are ready to review.',
        'success',
      );
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setBuilderLoading(false);
    }
  };

  const ruleCards = builderResult ? summarizeDefinition(builderResult.definition, isAr) : [];
  const suggestedTf =
    builderResult && typeof builderResult.suggested_backtest_config?.timeframe === 'string'
      ? builderResult.suggested_backtest_config.timeframe
      : '';
  const backtestHref = builderResult?.saved_strategy_key
    ? `/backtests?new=1&strategy=${encodeURIComponent(builderResult.saved_strategy_key)}${suggestedTf ? `&tf=${encodeURIComponent(suggestedTf)}` : ''}`
    : '/backtests';

  return (
    <div dir={isAr ? 'rtl' : 'ltr'}>
      <Panel title={isAr ? 'استراتيجية من وصفك' : 'Strategy from your words'}>
        <div className="flex flex-col gap-4">
          <p className="text-sm text-fg-2">
            {isAr
              ? 'اكتب فكرتك بالعربية أو الإنجليزية، وتتحول إلى قواعد يمكنك حفظها واختبارها مباشرة على بيانات تاريخية.'
              : 'Describe your idea in Arabic or English. It becomes validated rules you can save and backtest immediately.'}
          </p>

          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="inline-flex items-center gap-1 text-fg-3">
              <Sparkles className="size-3.5" aria-hidden />
              {isAr ? 'أمثلة سريعة:' : 'Quick examples:'}
            </span>
            {EXAMPLES.map((ex) => (
              <button
                key={ex.labelEn}
                type="button"
                onClick={() => setBuilderPrompt(isAr ? ex.ar : ex.en)}
                className="rounded-full border border-line bg-inset px-2.5 py-1 text-xs text-fg-2 transition-colors hover:border-accent/50 hover:bg-hover hover:text-fg"
              >
                {isAr ? ex.labelAr : ex.labelEn}
              </button>
            ))}
          </div>

          <Field label={isAr ? 'وصف الاستراتيجية' : 'Strategy Rules (Arabic or English)'}>
            {({ id }) => (
              <Textarea
                id={id}
                value={builderPrompt}
                onChange={(e) => setBuilderPrompt(e.target.value)}
                placeholder={isAr ? 'مثال: اشترِ عندما يتقاطع EMA 20 فوق EMA 50 ويكون RSI 14 فوق 55' : 'e.g. Buy when EMA 20 crosses above EMA 50 and RSI 14 > 55'}
              />
            )}
          </Field>
          <div className="flex flex-wrap items-center gap-3">
            <Button icon={Wand2} loading={builderLoading} onClick={() => runStrategyBuilder(false)}>
              {isAr ? 'حوّلها إلى قواعد' : 'Turn into rules'}
            </Button>
            <Button variant="secondary" icon={FlaskConical} loading={builderLoading} onClick={() => runStrategyBuilder(true)}>
              {isAr ? 'احفظها' : 'Save'}
            </Button>
            {builderResult?.saved_strategy_id && (
              <Link to={backtestHref} className={buttonClasses({ variant: 'primary', size: 'sm' })}>
                <Play className="size-3.5" aria-hidden />
                {isAr ? 'اختبرها الآن على الماضي' : 'Run backtest now'}
              </Link>
            )}
          </div>

          {builderResult && (
            <div className="flex flex-col gap-3 rounded-xl border border-line bg-inset p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <strong className="text-sm text-fg">{builderResult.name}</strong>
                <div className="flex items-center gap-2">
                  {builderResult.history != null && (
                    <Badge tone="neutral">
                      {isAr ? `تحتاج ${builderResult.history} شمعة` : `Needs ${builderResult.history} bars`}
                    </Badge>
                  )}
                  <Badge tone={builderResult.valid ? 'up' : 'danger'}>
                    {builderResult.valid ? (isAr ? 'قواعد صالحة' : 'Valid rules') : isAr ? 'قواعد غير صالحة' : 'Invalid rules'}
                  </Badge>
                </div>
              </div>
              <p className="text-sm leading-relaxed text-fg-2">
                {isAr ? builderResult.explanation_ar : builderResult.explanation_en}
              </p>

              {ruleCards.length > 0 && (
                <dl className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                  {ruleCards.map((r) => (
                    <div key={r.label} className="rounded-lg border border-line bg-surface px-3 py-2">
                      <dt className="text-[11px] text-fg-3">{r.label}</dt>
                      <dd className="mt-0.5 text-xs font-semibold text-fg">{r.value}</dd>
                    </div>
                  ))}
                </dl>
              )}

              <details className="text-sm">
                <summary className="cursor-pointer text-xs text-fg-3">{isAr ? 'عرض القواعد التقنية (JSON)' : 'Inspect technical rules (JSON)'}</summary>
                <pre dir="ltr" className="mt-2 max-h-64 overflow-auto rounded-lg border border-line bg-surface p-3 text-xs text-fg-2">
                  {JSON.stringify(builderResult.definition, null, 2)}
                </pre>
              </details>
            </div>
          )}
        </div>
      </Panel>
    </div>
  );
}
