import { AlertTriangle, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link } from 'react-router';
import { useServices, useToast } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select } from '@/components/ui/Form';
import { Panel } from '@/components/ui/Panel';
import type { ApexDirection, ApexRiskPreview, ApexRiskTolerance, ApexTpChoice, ApexTraderProfileUpdate, ApexTraderStyle } from '@/domain/apex';
import { traderUpdate } from '@/domain/apex';
import { useResource } from '@/hooks/useResource';
import { formatMoney, formatNumber, formatR } from '@/lib/format';
import { userMessage } from '@/services/errors';
import { fitText, type UiLang } from './apexText';
import { Num } from './apexUi';
import { FIT_TONE } from './tones';

const TP_CHOICES: readonly ApexTpChoice[] = ['conservative', 'balanced', 'runner'];
const QUICK_SL_OFFSETS = [15, 20, 25] as const;

/** Account, risk and notification choices the server uses to size every signal, plus a one-off sizing check. */
export function TraderSettings({ lang, lastPrice, onSaved }: { lang: UiLang; lastPrice: number | null; onSaved: () => void }) {
  const isAr = lang === 'ar';
  const services = useServices();
  const { notify } = useToast();
  const traderProfile = useResource('apex:profile', (signal) => services.apex.getTraderProfile({ signal }));
  const [dnaForm, setDnaForm] = useState<ApexTraderProfileUpdate>({
    style: 'intraday_balanced',
    tp_preference: 'balanced',
    risk_tolerance: 'medium',
    risk_pct: 0.5,
    daily_loss_limit_pct: 3.0,
    max_net_dir_risk_pct: 4.5,
    max_sl_pct_accept: 1.6,
    notify_mode: 'all',
    notify_open_updates: true,
    min_fit_score: 65,
    preferred_pillars: [],
    onboarding_completed: true,
    account_size: 10000,
    leverage: 100,
  });
  const balanceUnset = traderProfile.data ? !traderProfile.data.onboarding_completed && traderProfile.data.account_size === 10_000 : false;
  const microGradPct = traderProfile.data?.micro_graduation_pct ?? null;
  const [dnaSaving, setDnaSaving] = useState(false);
  const [previewEntry, setPreviewEntry] = useState('');
  const [previewSl, setPreviewSl] = useState('');
  const [previewDir, setPreviewDir] = useState<ApexDirection>('buy');
  const [riskPreview, setRiskPreview] = useState<ApexRiskPreview | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);

  useEffect(() => {
    const p = traderProfile.data;
    if (!p) return;
    setDnaForm({ ...traderUpdate(p), onboarding_completed: true });
  }, [traderProfile.data]);

  // Start the sizing check at the market, not at a made-up price.
  useEffect(() => {
    if (lastPrice === null) return;
    setPreviewEntry((v) => v || lastPrice.toFixed(2));
    setPreviewSl((v) => v || (lastPrice - 25).toFixed(2));
  }, [lastPrice]);

  const applyStopOffset = (offset: number) => {
    const entry = Number(previewEntry) || lastPrice;
    if (!entry || !Number.isFinite(entry)) return;
    const sl = previewDir === 'buy' ? entry - offset : entry + offset;
    setPreviewEntry(entry.toFixed(2));
    setPreviewSl(sl.toFixed(2));
  };

  const saveDna = async () => {
    setDnaSaving(true);
    try {
      // Read again first: balance, risk and alert choices are edited on their own pages.
      const latest = traderUpdate(await services.apex.getTraderProfile());
      const { style, tp_preference, risk_tolerance, leverage } = dnaForm;
      const saved = await services.apex.saveTraderProfile({ ...latest, style, tp_preference, risk_tolerance, leverage: leverage ?? null });
      traderProfile.setData(() => saved);
      onSaved();
      notify(isAr ? 'تم الحفظ.' : 'Saved.', 'success');
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setDnaSaving(false);
    }
  };

  const runPreview = async () => {
    const entry = Number(previewEntry);
    const sl = Number(previewSl);
    if (!Number.isFinite(entry) || !Number.isFinite(sl) || entry <= 0 || sl <= 0 || entry === sl) {
      notify(isAr ? 'تحقق من سعر الدخول والوقف.' : 'Check entry and stop prices.', 'warning');
      return;
    }
    setPreviewLoading(true);
    try {
      const out = await services.apex.riskPreview({
        symbol: 'XAUUSD',
        pillar: 'P03_Round50_AI',
        direction: previewDir,
        entry_price: entry,
        sl_price: sl,
        account_size: dnaForm.account_size ?? null,
        risk_pct: dnaForm.risk_pct,
        leverage: dnaForm.leverage ?? null,
      });
      setRiskPreview(out);
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setPreviewLoading(false);
    }
  };

  return (
    <div className="grid gap-5 lg:grid-cols-2">
      <Panel title={isAr ? 'حسابك' : 'Your account'}>
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-lg border border-line bg-inset px-3 py-2 text-sm text-fg-2">
            <span>
              {balanceUnset ? (isAr ? 'رصيد افتراضي' : 'Default balance') : isAr ? 'الرصيد' : 'Balance'}{' '}
              <Num className="font-semibold text-fg">${formatNumber(dnaForm.account_size ?? 0, 0)}</Num>
            </span>
            <span>
              {isAr ? 'المخاطرة بالصفقة' : 'Risk per trade'}{' '}
              <Num className="font-semibold text-fg">{formatNumber(dnaForm.risk_pct, 2)}%</Num>
            </span>
            <span>
              {isAr ? 'حد الخسارة اليومي' : 'Daily loss limit'}{' '}
              <Num className="font-semibold text-fg">{formatNumber(dnaForm.daily_loss_limit_pct, 1)}%</Num>
            </span>
            <Link to="/risk" className="ms-auto font-medium text-fg underline underline-offset-2">
              {isAr ? 'عدّلها في صفحة رأس المال' : 'Change in Capital'}
            </Link>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <Field label={isAr ? 'الرافعة المالية' : 'Leverage'}>
              {({ id }) => (
                <Input
                  id={id}
                  type="number"
                  min="1"
                  max="2000"
                  value={dnaForm.leverage ?? 100}
                  onChange={(e) => setDnaForm((f) => ({ ...f, leverage: Number(e.target.value) }))}
                />
              )}
            </Field>
            <Field label={isAr ? 'تحمّل المخاطرة' : 'Risk tolerance'}>
              {({ id }) => (
                <Select
                  id={id}
                  value={dnaForm.risk_tolerance}
                  onChange={(e) => setDnaForm((f) => ({ ...f, risk_tolerance: e.target.value as ApexRiskTolerance }))}
                >
                  <option value="low">{isAr ? 'منخفض' : 'Low'}</option>
                  <option value="medium">{isAr ? 'متوسط' : 'Medium'}</option>
                  <option value="high">{isAr ? 'مرتفع' : 'High'}</option>
                </Select>
              )}
            </Field>
          </div>

          {(dnaForm.account_size ?? 10000) < 3500 && (
            <div className="flex flex-col gap-2 rounded-lg border border-warning/40 bg-warning-soft px-3 py-2.5 text-xs text-fg">
              <div className="flex items-start gap-2">
                <ShieldCheck className="mt-0.5 size-4 shrink-0 text-warning" />
                <span>
                  {isAr
                    ? 'حسابك صغير: ستظهر لك ملاحظة عندما يكون الوقف أبعد من 70$ أو المخاطرة أعلى من 7.5%.'
                    : 'Small account: you get a warning when the stop is wider than $70 or the risk is above 7.5%.'}
                </span>
              </div>
              {microGradPct != null && (
                <div className="flex flex-col gap-1">
                  <div className="flex justify-between text-[11px] text-fg-2">
                    <span>{isAr ? 'التدرّج نحو حجم الحساب الكامل ($3,500)' : 'Progress toward full account sizing ($3,500)'}</span>
                    <Num className="font-semibold">{formatNumber(microGradPct, 0)}%</Num>
                  </div>
                  <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface">
                    <div className="h-full rounded-full bg-warning" style={{ width: `${Math.min(100, Math.max(4, microGradPct))}%` }} />
                  </div>
                </div>
              )}
            </div>
          )}

          <div className="grid grid-cols-2 gap-3">
            <Field label={isAr ? 'أسلوب التداول' : 'Trading style'}>
              {({ id }) => (
                <Select id={id} value={dnaForm.style} onChange={(e) => setDnaForm((f) => ({ ...f, style: e.target.value as ApexTraderStyle }))}>
                  <option value="scalp">{isAr ? 'سكالبينغ' : 'Scalping'}</option>
                  <option value="intraday_balanced">{isAr ? 'يومي متوازن' : 'Intraday'}</option>
                  <option value="selective_trend">{isAr ? 'مع الاتجاه' : 'Trend'}</option>
                </Select>
              )}
            </Field>
            <Field label={isAr ? 'خطة الأهداف' : 'Target plan'}>
              {({ id }) => (
                <Select
                  id={id}
                  value={dnaForm.tp_preference}
                  onChange={(e) => setDnaForm((f) => ({ ...f, tp_preference: e.target.value as ApexTpChoice }))}
                >
                  <option value="conservative">{isAr ? 'محافظة' : 'Conservative'}</option>
                  <option value="balanced">{isAr ? 'متوازنة' : 'Balanced'}</option>
                  <option value="runner">{isAr ? 'طويلة النفس' : 'Runner'}</option>
                </Select>
              )}
            </Field>
          </div>

          <Link to="/alerts" className="text-sm font-medium text-fg underline underline-offset-2">
            {isAr ? 'اختر الإشارات التي تصلك تنبيهاتها' : 'Choose which signals send you an alert'}
          </Link>

          <Button loading={dnaSaving} onClick={saveDna}>
            {isAr ? 'حفظ' : 'Save'}
          </Button>
        </div>
      </Panel>

      <Panel title={isAr ? 'احسب حجم صفقة' : 'Size a trade'}>
        <div className="flex flex-col gap-3">
          <div className="grid grid-cols-3 gap-2">
            <Field label={isAr ? 'الاتجاه' : 'Side'}>
              {({ id }) => (
                <Select id={id} value={previewDir} onChange={(e) => setPreviewDir(e.target.value as ApexDirection)}>
                  <option value="buy">{isAr ? 'شراء' : 'Buy'}</option>
                  <option value="sell">{isAr ? 'بيع' : 'Sell'}</option>
                </Select>
              )}
            </Field>
            <Field label={isAr ? 'سعر الدخول' : 'Entry'}>
              {({ id }) => <Input id={id} dir="ltr" type="number" value={previewEntry} onChange={(e) => setPreviewEntry(e.target.value)} />}
            </Field>
            <Field label={isAr ? 'وقف الخسارة' : 'Stop'}>
              {({ id }) => <Input id={id} dir="ltr" type="number" value={previewSl} onChange={(e) => setPreviewSl(e.target.value)} />}
            </Field>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 text-xs">
            <span className="text-fg-3">{isAr ? 'مسافة وقف سريعة:' : 'Quick stop:'}</span>
            {QUICK_SL_OFFSETS.map((d) => (
              <Button key={d} size="sm" variant="ghost" onClick={() => applyStopOffset(d)}>
                <Num>${d}</Num>
              </Button>
            ))}
            {lastPrice != null && (
              <Button
                size="sm"
                variant="ghost"
                className="ms-auto"
                onClick={() => {
                  setPreviewEntry(lastPrice.toFixed(2));
                  setPreviewSl((previewDir === 'buy' ? lastPrice - 20 : lastPrice + 20).toFixed(2));
                }}
              >
                {isAr ? 'السعر الحالي' : 'Use live price'}
              </Button>
            )}
          </div>
          <Button variant="secondary" loading={previewLoading} onClick={runPreview}>
            {isAr ? 'احسب' : 'Calculate'}
          </Button>

          {riskPreview && (
            <div className="flex flex-col gap-3 rounded-lg border border-line bg-inset p-3 text-xs">
              <div className="flex items-center justify-between">
                <span className="text-sm font-semibold text-fg">{isAr ? 'النتيجة لحسابك' : 'For your account'}</span>
                <Badge tone={FIT_TONE[riskPreview.personal_plan.fit_grade]}>
                  {fitText(riskPreview.personal_plan.fit_grade, lang)}
                </Badge>
              </div>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                <div>
                  <span className="text-fg-3">{isAr ? 'حجم الصفقة (لوت)' : 'Size (lots)'}</span>
                  <p dir="ltr" className="num text-start text-base font-bold text-accent">
                    {formatNumber(riskPreview.personal_plan.recommended_lots, 2)}
                  </p>
                </div>
                <div>
                  <span className="text-fg-3">{isAr ? 'المخاطرة ($)' : 'Risk ($)'}</span>
                  <p dir="ltr" className="num text-start text-base font-bold text-fg">
                    ${formatNumber(riskPreview.personal_plan.effective_risk_usd, 2)}
                  </p>
                </div>
                <div>
                  <span className="text-fg-3">{isAr ? 'المخاطرة (%)' : 'Risk (%)'}</span>
                  <p dir="ltr" className="num text-start text-base font-bold text-fg">
                    {formatNumber(riskPreview.personal_plan.effective_risk_pct, 2)}%
                  </p>
                </div>
                <div>
                  <span className="text-fg-3">{isAr ? 'الهامش المطلوب' : 'Margin'}</span>
                  <p dir="ltr" className={`num text-start text-base font-bold ${riskPreview.personal_plan.margin_ok ? 'text-fg' : 'text-warning'}`}>
                    ${formatNumber(riskPreview.personal_plan.margin_required_usd, 0)}
                  </p>
                </div>
              </div>

              {riskPreview.multi_tp?.options && (
                <div className="border-t border-line pt-2.5">
                  <p className="mb-1.5 font-medium text-fg-2">{isAr ? 'خطط الأهداف المقترحة والعائد التقديري' : 'Target plans & estimated reward'}</p>
                  <div className="grid gap-1.5">
                    {TP_CHOICES.map((c) => {
                      const opt = riskPreview.multi_tp.options[c];
                      if (!opt) return null;
                      const est1 = riskPreview.personal_plan.effective_risk_usd * opt.tp1_r;
                      return (
                        <div key={c} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-line bg-surface px-2.5 py-1.5">
                          <span className="font-medium text-fg">
                            {isAr ? opt.label_ar : opt.label_en}
                            {c === riskPreview.personal_plan.recommended_tp_choice && (
                              <Badge tone="accent" className="ms-1.5">
                                {isAr ? 'الموصى بها' : 'Recommended'}
                              </Badge>
                            )}
                          </span>
                          <span className="text-fg-2">
                            TP1 <Num className="font-semibold text-up">{formatNumber(opt.tp1_price, 2)}</Num>{' '}
                            <Num>({formatR(opt.tp1_r)} ≈ {formatMoney(est1, 'USD', { signed: true })})</Num>
                            {opt.tp2_price != null && (
                              <>
                                {' · '}TP2 <Num className="font-semibold text-up">{formatNumber(opt.tp2_price, 2)}</Num>
                              </>
                            )}
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}

              {(isAr ? riskPreview.personal_plan.warnings_ar : riskPreview.personal_plan.warnings_en).map((w) => (
                <p key={w} className="flex items-start gap-1.5 text-warning">
                  <AlertTriangle className="mt-0.5 size-3.5 shrink-0" />
                  <span>{w}</span>
                </p>
              ))}
            </div>
          )}
        </div>
      </Panel>
    </div>
  );
}
