import { AlertTriangle, ShieldCheck } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useServices, useToast } from '@/app/contexts';
import { Badge } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select, Switch } from '@/components/ui/Form';
import { Panel } from '@/components/ui/Panel';
import type { ApexDirection, ApexNotifyMode, ApexRiskPreview, ApexRiskTolerance, ApexTpChoice, ApexTraderProfileUpdate, ApexTraderStyle } from '@/domain/apex';
import { useResource } from '@/hooks/useResource';
import { formatNumber } from '@/lib/format';
import { userMessage } from '@/services/errors';
import { fitText, type UiLang } from './apexText';
import { FIT_TONE } from './tones';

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
  const [dnaSaving, setDnaSaving] = useState(false);
  const [previewEntry, setPreviewEntry] = useState('');
  const [previewSl, setPreviewSl] = useState('');
  const [previewDir, setPreviewDir] = useState<ApexDirection>('buy');
  const [riskPreview, setRiskPreview] = useState<ApexRiskPreview | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);

  useEffect(() => {
    const p = traderProfile.data;
    if (!p) return;
    setDnaForm({
      style: p.style,
      tp_preference: p.tp_preference,
      risk_tolerance: p.risk_tolerance,
      risk_pct: p.risk_pct,
      daily_loss_limit_pct: p.daily_loss_limit_pct,
      max_net_dir_risk_pct: p.max_net_dir_risk_pct,
      max_sl_pct_accept: p.max_sl_pct_accept,
      notify_mode: p.notify_mode,
      notify_open_updates: p.notify_open_updates,
      min_fit_score: p.min_fit_score,
      preferred_pillars: p.preferred_pillars,
      onboarding_completed: true,
      account_size: p.account_size,
      leverage: p.leverage,
    });
  }, [traderProfile.data]);

  // Start the sizing check at the market, not at a made-up price.
  useEffect(() => {
    if (lastPrice === null) return;
    setPreviewEntry((v) => v || lastPrice.toFixed(2));
    setPreviewSl((v) => v || (lastPrice - 25).toFixed(2));
  }, [lastPrice]);

  const saveDna = async () => {
    setDnaSaving(true);
    try {
      const saved = await services.apex.saveTraderProfile(dnaForm);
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
            <Panel
              title={isAr ? 'حسابك وتنبيهاتك' : 'Your account and notifications'}
            >
              <div className="flex flex-col gap-3">
                <div className="grid grid-cols-2 gap-3">
                  <Field label={isAr ? 'رصيد الحساب ($)' : 'Account balance ($)'}>
                    {({ id }) => (
                      <Input
                        id={id}
                        type="number"
                        min="100"
                        step="100"
                        value={dnaForm.account_size ?? 10000}
                        onChange={(e) => setDnaForm((f) => ({ ...f, account_size: Number(e.target.value) }))}
                      />
                    )}
                  </Field>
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
                </div>

                {(dnaForm.account_size ?? 10000) < 3500 && (
                  <div className="flex items-start gap-2 rounded-lg border border-warning/40 bg-warning-soft px-3 py-2 text-xs text-fg">
                    <ShieldCheck className="mt-0.5 size-4 shrink-0 text-warning" />
                    <span>
                      {isAr
                        ? 'حسابك صغير: ستظهر لك ملاحظة عندما يكون الوقف أبعد من 70$ أو المخاطرة أعلى من 7.5%.'
                        : 'Small account: you get a warning when the stop is wider than $70 or the risk is above 7.5%.'}
                    </span>
                  </div>
                )}

                <div className="grid grid-cols-2 gap-3">
                  <Field label={isAr ? 'أسلوب التداول' : 'Trading style'}>
                    {({ id }) => (
                      <Select
                        id={id}
                        value={dnaForm.style}
                        onChange={(e) => setDnaForm((f) => ({ ...f, style: e.target.value as ApexTraderStyle }))}
                      >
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

                <div className="grid gap-3 sm:grid-cols-3">
                  <Field label={isAr ? 'المخاطرة %' : 'Risk %'}>
                    {({ id }) => (
                      <Input
                        id={id}
                        type="number"
                        step="0.1"
                        min="0.1"
                        max="5"
                        value={dnaForm.risk_pct}
                        onChange={(e) => setDnaForm((f) => ({ ...f, risk_pct: Number(e.target.value) }))}
                      />
                    )}
                  </Field>
                  <Field label={isAr ? 'حد الخسارة اليومي %' : 'Daily loss limit %'}>
                    {({ id }) => (
                      <Input
                        id={id}
                        type="number"
                        step="0.5"
                        min="0.5"
                        max="20"
                        value={dnaForm.daily_loss_limit_pct}
                        onChange={(e) => setDnaForm((f) => ({ ...f, daily_loss_limit_pct: Number(e.target.value) }))}
                      />
                    )}
                  </Field>
                  <Field label={isAr ? 'تحمّل المخاطرة' : 'Risk tolerance'}>
                    {({ id }) => (
                      <Select
                        id={id}
                        value={dnaForm.risk_tolerance}
                        onChange={(e) =>
                          setDnaForm((f) => ({ ...f, risk_tolerance: e.target.value as ApexRiskTolerance }))
                        }
                      >
                        <option value="low">{isAr ? 'منخفض' : 'Low'}</option>
                        <option value="medium">{isAr ? 'متوسط' : 'Medium'}</option>
                        <option value="high">{isAr ? 'مرتفع' : 'High'}</option>
                      </Select>
                    )}
                  </Field>
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <Field label={isAr ? 'أي إشارات تصلك' : 'Which signals to send me'}>
                    {({ id }) => (
                      <Select
                        id={id}
                        value={dnaForm.notify_mode}
                        onChange={(e) =>
                          setDnaForm((f) => ({ ...f, notify_mode: e.target.value as ApexNotifyMode }))
                        }
                      >
                        <option value="all">{isAr ? 'كل الإشارات' : 'All signals'}</option>
                        <option value="matched_only">{isAr ? 'المناسبة لي فقط' : 'Only those that fit me'}</option>
                      </Select>
                    )}
                  </Field>
                  <Field label={isAr ? 'أقل درجة تناسب (0 إلى 100)' : 'Lowest fit score (0–100)'}>
                    {({ id }) => (
                      <Input
                        id={id}
                        type="number"
                        min="0"
                        max="100"
                        value={dnaForm.min_fit_score}
                        onChange={(e) => setDnaForm((f) => ({ ...f, min_fit_score: Number(e.target.value) }))}
                      />
                    )}
                  </Field>
                </div>

                <Switch
                  checked={dnaForm.notify_open_updates}
                  onChange={(v) => setDnaForm((f) => ({ ...f, notify_open_updates: v }))}
                  label={isAr ? 'أرسل تحديثات الصفقات المفتوحة' : 'Send updates on open trades'}
                />

                <Button loading={dnaSaving} onClick={saveDna}>
                  {isAr ? 'حفظ' : 'Save'}
                </Button>
              </div>
            </Panel>

            <Panel
              title={isAr ? 'احسب حجم صفقة' : 'Size a trade'}
            >
              <div className="flex flex-col gap-3">
                <div className="grid grid-cols-3 gap-2">
                  <Field label={isAr ? 'الاتجاه' : 'Side'}>
                    {({ id }) => (
                      <Select
                        id={id}
                        value={previewDir}
                        onChange={(e) => setPreviewDir(e.target.value as ApexDirection)}
                      >
                        <option value="buy">{isAr ? 'شراء' : 'Buy'}</option>
                        <option value="sell">{isAr ? 'بيع' : 'Sell'}</option>
                      </Select>
                    )}
                  </Field>
                  <Field label={isAr ? 'سعر الدخول' : 'Entry'}>
                    {({ id }) => (
                      <Input id={id} type="number" value={previewEntry} onChange={(e) => setPreviewEntry(e.target.value)} />
                    )}
                  </Field>
                  <Field label={isAr ? 'وقف الخسارة' : 'Stop'}>
                    {({ id }) => (
                      <Input id={id} type="number" value={previewSl} onChange={(e) => setPreviewSl(e.target.value)} />
                    )}
                  </Field>
                </div>
                <Button variant="secondary" loading={previewLoading} onClick={runPreview}>
                  {isAr ? 'احسب' : 'Calculate'}
                </Button>

                {riskPreview && (
                  <div className="flex flex-col gap-3 rounded-lg border border-line bg-inset p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-semibold text-fg">
                        {isAr ? 'النتيجة لحسابك' : 'For your account'}
                      </span>
                      <Badge tone={FIT_TONE[riskPreview.personal_plan.fit_grade]}>
                        {fitText(riskPreview.personal_plan.fit_grade, lang)}
                      </Badge>
                    </div>
                    <div className="grid grid-cols-3 gap-2">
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
                    </div>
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
