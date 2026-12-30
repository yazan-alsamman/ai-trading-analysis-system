import { FlaskConical, Wand2 } from 'lucide-react';
import { useState } from 'react';
import { Link } from 'react-router';
import { useServices, useToast } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Field, Textarea } from '@/components/ui/Form';
import { Panel } from '@/components/ui/Panel';
import type { StrategyFromTextResult } from '@/domain/apex';
import { userMessage } from '@/services/errors';
import { LanguageSwitch } from './apexUi';
import { useUiLang } from './useUiLang';

/** Plain text → a validated custom strategy the user can save and backtest. */
export function StrategyFromText({ onSaved }: { onSaved?: () => void }) {
  const services = useServices();
  const { notify } = useToast();
  const [lang, setLang] = useUiLang();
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

  return (
    <div dir={isAr ? 'rtl' : 'ltr'}>
      <Panel title={isAr ? 'استراتيجية من وصفك' : 'Strategy from your words'} actions={<LanguageSwitch lang={lang} onChange={setLang} />}>
            <div className="flex flex-col gap-4">
              <p className="text-sm text-fg-2">
                {isAr
                  ? 'اكتب فكرتك بالعربية أو الإنجليزية، وتتحول إلى قواعد يمكنك حفظها واختبارها.'
                  : 'Describe your idea in Arabic or English. It becomes rules you can save and backtest.'}
              </p>
              <Field label={isAr ? 'وصف الاستراتيجية' : 'Strategy Rules (Arabic or English)'}>
                {({ id }) => (
                  <Textarea
                    id={id}
                    value={builderPrompt}
                    onChange={(e) => setBuilderPrompt(e.target.value)}
                    placeholder="مثال: اشترِ عندما يتقاطع EMA 20 فوق EMA 50 ويكون RSI 14 فوق 55"
                  />
                )}
              </Field>
              <div className="flex flex-wrap items-center gap-3">
                <Button icon={Wand2} loading={builderLoading} onClick={() => runStrategyBuilder(false)}>
                  {isAr ? 'حوّلها إلى قواعد' : 'Turn into rules'}
                </Button>
                <Button
                  variant="secondary"
                  icon={FlaskConical}
                  loading={builderLoading}
                  onClick={() => runStrategyBuilder(true)}
                >
                  {isAr ? 'احفظها' : 'Save'}
                </Button>
                {builderResult?.saved_strategy_id && (
                  <Link
                    to="/backtests"
                    className="text-sm font-medium text-accent underline underline-offset-2"
                  >
                    {isAr ? 'افتح الاختبار' : 'Open backtests'}
                  </Link>
                )}
              </div>

              {builderResult && (
                <div className="flex flex-col gap-3 rounded-xl border border-line bg-inset p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <strong className="text-sm text-fg">{builderResult.name}</strong>
                    <div className="flex items-center gap-2">
                      <Badge tone={builderResult.valid ? 'up' : 'danger'}>
                        {builderResult.valid ? (isAr ? 'قواعد صالحة' : 'Valid rules') : isAr ? 'قواعد غير صالحة' : 'Invalid rules'}
                      </Badge>
                    </div>
                  </div>
                  <p className="text-sm text-fg-2">
                    {isAr ? builderResult.explanation_ar : builderResult.explanation_en}
                  </p>
                  <details className="text-sm">
                    <summary className="cursor-pointer text-fg-3">{isAr ? 'القواعد كما ستُحفظ' : 'Rules as they will be saved'}</summary>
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
