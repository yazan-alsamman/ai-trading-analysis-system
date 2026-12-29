import {
  Activity,
  AlertTriangle,
  Bot,
  CheckCircle2,
  FlaskConical,
  Lock,
  Radar as RadarIcon,
  RefreshCw,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  TrendingDown,
  TrendingUp,
  Wand2,
} from 'lucide-react';
import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { usePreferences, useServices, useToast } from '@/app/contexts';
import { Badge, type BadgeTone } from '@/components/ui/Badge';
import { Button } from '@/components/ui/Button';
import { Field, Input, Select, Switch, Textarea } from '@/components/ui/Form';
import { Page, PageHeader, Panel, Stat } from '@/components/ui/Panel';
import { SegmentedControl } from '@/components/ui/SegmentedControl';
import { EmptyState, ErrorState, Loading, SkeletonRows } from '@/components/ui/StateViews';
import { TableRegion, Td, Th } from '@/components/ui/Table';
import type {
  ApexDirection,
  ApexFitGrade,
  ApexNotifyMode,
  ApexRiskPreview,
  ApexRiskTolerance,
  ApexSetup,
  ApexTpChoice,
  ApexTraderProfileUpdate,
  ApexTraderStyle,
  ApexWhatIfResult,
  StrategyFromTextResult,
} from '@/domain/apex';
import { usePageTitle } from '@/hooks/usePageTitle';
import { useResource } from '@/hooks/useResource';
import { formatDateTime, formatNumber } from '@/lib/format';
import { userMessage } from '@/services/errors';
import { ExperimentalNotice } from './ExperimentalNotice';

type ApexTab = 'live' | 'radar' | 'dna' | 'builder';

const FIT_TONE: Record<ApexFitGrade, BadgeTone> = {
  excellent: 'up',
  good: 'accent',
  caution: 'warning',
  skip: 'danger',
};

const STATE_TONE: Record<string, BadgeTone> = {
  signalled: 'info',
  open: 'accent',
  partial_be: 'up',
  trailing: 'up',
  closed: 'neutral',
};

function SetupCard({
  setup,
  lang,
  timeZone,
}: {
  setup: ApexSetup;
  lang: 'ar' | 'en';
  timeZone: string;
}) {
  const isAr = lang === 'ar';
  const navigate = useNavigate();
  const [tpChoice, setTpChoice] = useState<ApexTpChoice>(
    setup.personal_plan?.recommended_tp_choice ?? setup.multi_tp?.official_choice ?? 'balanced',
  );
  const isBuy = setup.direction === 'buy';
  const title = isAr
    ? (setup.pillar_title_ar ?? setup.pillar)
    : (setup.pillar_title_en ?? setup.pillar);
  const plan = setup.personal_plan;

  if (setup.locked) {
    return (
      <div className="flex flex-col gap-3 rounded-xl border border-warning/40 bg-surface p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Badge tone={isBuy ? 'up' : 'down'}>
              {isBuy ? <TrendingUp className="size-3" /> : <TrendingDown className="size-3" />}
              {isBuy ? (isAr ? 'شراء' : 'BUY') : isAr ? 'بيع' : 'SELL'}
            </Badge>
            <strong className="text-sm text-fg">{setup.symbol}</strong>
            <span className="text-xs text-fg-2">{title}</span>
          </div>
          <Badge tone="warning">
            <Lock className="size-3" />
            {isAr ? 'اشتراك مطلوب' : 'Subscription required'}
          </Badge>
        </div>
        <p className="text-xs text-fg-2">
          {isAr
            ? 'تفاصيل الدخول والوقف واللوت الشخصي وخيارات Multi-TP وTreeSHAP متاحة للمشتركين النشطين في باقة الإشارات.'
            : 'Live entry, stop, personal optimal lot, Multi-TP options, and TreeSHAP drivers require an active signals subscription.'}
        </p>
        <div className="flex items-center justify-between text-xs text-fg-3">
          <span>
            {isAr ? 'تحديث:' : 'Updated:'} {formatDateTime(Date.parse(setup.updated_at), timeZone)}
          </span>
          <Link to="/community/experts" className="font-medium text-accent underline underline-offset-2">
            {isAr ? 'تفعيل الاشتراك' : 'View subscription plans'}
          </Link>
        </div>
      </div>
    );
  }

  const activeTp = setup.multi_tp?.options?.[tpChoice];
  const expl = isAr ? setup.explanation_ar : setup.explanation_en;
  const warnings = isAr ? (plan?.warnings_ar ?? []) : (plan?.warnings_en ?? []);

  return (
    <div className="flex flex-col gap-4 rounded-xl border border-line bg-surface p-4">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone={isBuy ? 'up' : 'down'}>
            {isBuy ? <TrendingUp className="size-3" /> : <TrendingDown className="size-3" />}
            {isBuy ? (isAr ? 'شراء' : 'BUY') : isAr ? 'بيع' : 'SELL'}
          </Badge>
          <strong className="text-base text-fg">{setup.symbol}</strong>
          <span className="text-sm text-fg-2">{title}</span>
          <Badge tone={STATE_TONE[setup.state] ?? 'neutral'}>{setup.state}</Badge>
          {setup.sl_taper_applied && (
            <Badge tone="warning">{isAr ? 'تخفيف Soft-SL 0.65x' : 'Soft-SL Taper 0.65x'}</Badge>
          )}
        </div>
        {plan && (
          <Badge tone={FIT_TONE[plan.fit_grade]}>
            {isAr ? `التوافق ${plan.fit_score}/100` : `Fit ${plan.fit_score}/100`} · {plan.fit_grade}
          </Badge>
        )}
      </div>

      {/* Price & Personal Sizing Strip */}
      <div className="grid grid-cols-2 gap-3 rounded-lg border border-line bg-inset p-3 sm:grid-cols-4">
        <div>
          <p className="text-xs text-fg-3">{isAr ? 'سعر الدخول' : 'Entry'}</p>
          <p className="num text-sm font-semibold text-fg">
            {setup.entry_price !== null ? formatNumber(setup.entry_price, 2) : '—'}
          </p>
        </div>
        <div>
          <p className="text-xs text-fg-3">{isAr ? 'الوقف الحالي' : 'Current SL'}</p>
          <p className="num text-sm font-semibold text-down">
            {setup.current_sl !== null ? formatNumber(setup.current_sl, 2) : '—'}
            {setup.sl_dist !== null && (
              <span className="ml-1 text-xs text-fg-3">(${formatNumber(setup.sl_dist, 1)})</span>
            )}
          </p>
        </div>
        <div>
          <p className="text-xs text-fg-3">{isAr ? 'اللوت الأمثل لك' : 'Your Optimal Lot'}</p>
          <p className="num text-sm font-semibold text-accent">
            {plan ? `${formatNumber(plan.recommended_lots, 2)} lot` : '—'}
          </p>
        </div>
        <div>
          <p className="text-xs text-fg-3">{isAr ? 'المخاطرة لحسابك' : 'Your Risk'}</p>
          <p className="num text-sm font-semibold text-fg">
            {plan ? `$${formatNumber(plan.effective_risk_usd, 2)} (${formatNumber(plan.effective_risk_pct, 2)}%)` : '—'}
          </p>
        </div>
      </div>

      {/* Micro / Risk Warnings */}
      {warnings.length > 0 && (
        <div className="flex flex-col gap-1 rounded-lg border border-warning/40 bg-warning-soft px-3 py-2 text-xs text-fg">
          {warnings.map((w) => (
            <p key={w} className="flex items-start gap-1.5">
              <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-warning" />
              <span>{w}</span>
            </p>
          ))}
        </div>
      )}

      {/* Multi-TP 3-Option Selector */}
      {setup.multi_tp?.options && (
        <div className="flex flex-col gap-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-semibold uppercase tracking-wide text-fg-3">
              {isAr ? 'خيارات جني الأرباح Multi-TP' : 'Multi-TP Choices'}
            </span>
            <SegmentedControl
              label="Multi-TP choice"
              size="sm"
              value={tpChoice}
              options={[
                { value: 'conservative', label: isAr ? 'محافظ 1R' : 'Conservative' },
                { value: 'balanced', label: isAr ? 'متوازن v5.06' : 'Balanced v5.06' },
                { value: 'runner', label: isAr ? 'طويل النفس' : 'Runner' },
              ]}
              onChange={(v) => setTpChoice(v as ApexTpChoice)}
            />
          </div>
          {activeTp && (
            <div className="rounded-lg border border-line bg-inset/60 px-3 py-2 text-xs text-fg-2">
              <div className="flex flex-wrap items-center gap-3 font-medium text-fg">
                <span>
                  TP1: <strong className="num text-up">{formatNumber(activeTp.tp1_price, 2)}</strong> (+
                  {formatNumber(activeTp.tp1_r, 2)}R)
                </span>
                {activeTp.tp2_price != null && activeTp.tp2_r != null && (
                  <span>
                    TP2: <strong className="num text-up">{formatNumber(activeTp.tp2_price, 2)}</strong> (+
                    {formatNumber(activeTp.tp2_r, 2)}R)
                  </span>
                )}
                {activeTp.exit_by_ny && <span className="text-fg-3">EOD: {activeTp.exit_by_ny}</span>}
              </div>
              <p className="mt-1">{isAr ? activeTp.summary_ar : activeTp.summary_en}</p>
            </div>
          )}
        </div>
      )}

      {/* TreeSHAP & Explanation */}
      {(expl || setup.shap_why) && (
        <div className="flex flex-col gap-2 rounded-lg border border-line bg-inset/40 p-3">
          <span className="text-xs font-semibold uppercase tracking-wide text-fg-3">
            {isAr ? 'لماذا هذه الصفقة؟ (TreeSHAP + AI)' : 'Why this setup (TreeSHAP + AI)'}
          </span>
          {expl && <p className="text-sm leading-relaxed text-fg-2">{expl}</p>}
          {setup.shap_why && (
            <div className="flex flex-wrap gap-1.5">
              {(setup.shap_why.top_positive ?? []).slice(0, 4).map((f) => (
                <Badge key={`pos-${f.feature}`} tone="up">
                  + {isAr ? (f.label_ar ?? f.feature) : (f.label_en ?? f.feature)} ({f.contribution >= 0 ? '+' : ''}
                  {formatNumber(f.contribution, 2)})
                </Badge>
              ))}
              {(setup.shap_why.top_negative ?? []).slice(0, 2).map((f) => (
                <Badge key={`neg-${f.feature}`} tone="down">
                  {isAr ? (f.label_ar ?? f.feature) : (f.label_en ?? f.feature)} ({formatNumber(f.contribution, 2)})
                </Badge>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Open Trade Lifecycle Timeline */}
      {setup.updates.length > 0 && (
        <div className="flex flex-col gap-1.5">
          <span className="text-xs font-semibold uppercase tracking-wide text-fg-3">
            {isAr ? 'الخط الزمني لتحديثات الصفقة' : 'Open-Trade Updates Timeline'}
          </span>
          <ol className="flex flex-wrap gap-2">
            {setup.updates.map((u, idx) => (
              <li
                key={`${u.kind}-${idx}`}
                className="flex items-center gap-1.5 rounded-md border border-line bg-inset px-2.5 py-1 text-xs text-fg-2"
              >
                <CheckCircle2 className="size-3 text-up" />
                <span className="font-medium text-fg">{u.kind}</span>
                <span className="text-fg-3">{formatDateTime(Date.parse(u.ts), timeZone)}</span>
              </li>
            ))}
          </ol>
        </div>
      )}

      {/* Actions */}
      <div className="flex items-center justify-between border-t border-line pt-2.5">
        <span className="text-xs text-fg-3">
          {setup.percentile_score !== null
            ? `${isAr ? 'ثقة AI:' : 'AI Percentile:'} ${formatNumber(setup.percentile_score * 100, 0)}%`
            : setup.pillar}
        </span>
        <Button
          size="sm"
          variant="ghost"
          icon={Bot}
          onClick={() =>
            navigate(
              `/assistant?apex_setup_id=${encodeURIComponent(setup.setup_id)}&q=${encodeURIComponent(
                isAr
                  ? `اشرح لي صفقة ${title} على ${setup.symbol} وحجم اللوت الأنسب لحسابي.`
                  : `Explain the active ${title} setup on ${setup.symbol} and optimal lot size for my account.`,
              )}`,
            )
          }
        >
          {isAr ? 'ناقش الصفقة مع المساعد' : 'Ask AI about this trade'}
        </Button>
      </div>
    </div>
  );
}

export function ApexLivePage() {
  usePageTitle('GOLD APEX v5.06');
  const services = useServices();
  const { timeZone } = usePreferences();
  const { notify } = useToast();
  const [params, setParams] = useSearchParams();
  const [lang, setLang] = useState<'ar' | 'en'>('ar');
  const isAr = lang === 'ar';

  const tabParam = params.get('tab');
  const tab: ApexTab =
    tabParam === 'radar' || tabParam === 'dna' || tabParam === 'builder' ? tabParam : 'live';

  const overview = useResource('apex:overview', (signal) => services.apex.overview({ signal }));
  const openSetups = useResource('apex:open', (signal) => services.apex.openSetups({ limit: 50 }, { signal }));
  const closedSetups = useResource('apex:closed', (signal) => services.apex.closedSetups({ limit: 30 }, { signal }));
  const radar = useResource('apex:radar', (signal) => services.apex.radar('XAUUSD', { signal }));
  const traderProfile = useResource('apex:profile', (signal) => services.apex.getTraderProfile({ signal }));

  // What-If simulator state
  const [whatIfPrice, setWhatIfPrice] = useState('3565');
  const [whatIfLoading, setWhatIfLoading] = useState(false);
  const [whatIfRes, setWhatIfRes] = useState<ApexWhatIfResult | null>(null);

  // Trader DNA form state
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
  const [previewEntry, setPreviewEntry] = useState('3550');
  const [previewSl, setPreviewSl] = useState('3525');
  const [previewDir, setPreviewDir] = useState<ApexDirection>('buy');
  const [riskPreview, setRiskPreview] = useState<ApexRiskPreview | null>(null);
  const [previewLoading, setPreviewLoading] = useState(false);

  // AI Strategy Builder state
  const [builderPrompt, setBuilderPrompt] = useState(
    'اشترِ عندما يتقاطع EMA 20 فوق EMA 50 ويكون RSI 14 فوق 55 مع فلتر ADX 25',
  );
  const [builderSave, setBuilderSave] = useState(false);
  const [builderLoading, setBuilderLoading] = useState(false);
  const [builderResult, setBuilderResult] = useState<StrategyFromTextResult | null>(null);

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

  const reloadAll = () => {
    overview.reload();
    openSetups.reload();
    closedSetups.reload();
    radar.reload();
  };

  const runWhatIf = async () => {
    const px = Number(whatIfPrice);
    if (!Number.isFinite(px) || px <= 0) {
      notify(isAr ? 'أدخل سعراً صالحاً للمحاكاة.' : 'Enter a valid price.', 'warning');
      return;
    }
    setWhatIfLoading(true);
    try {
      const res = await services.apex.whatIf({ symbol: 'XAUUSD', hypothetical_close: px });
      setWhatIfRes(res);
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setWhatIfLoading(false);
    }
  };

  const saveDna = async () => {
    setDnaSaving(true);
    try {
      const saved = await services.apex.saveTraderProfile(dnaForm);
      traderProfile.setData(() => saved);
      openSetups.reload();
      notify(isAr ? 'تم حفظ ملف المتداول الشخصي بنجاح.' : 'Trader DNA profile saved.', 'success');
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

  const runStrategyBuilder = async (saveNow: boolean) => {
    if (builderPrompt.trim().length < 5) {
      notify(isAr ? 'اكتب وصفاً أوضح للاستراتيجية.' : 'Describe your strategy rules first.', 'warning');
      return;
    }
    setBuilderLoading(true);
    try {
      const out = await services.apex.strategyFromText({ prompt: builderPrompt.trim(), save: saveNow });
      setBuilderResult(out);
      notify(
        saveNow
          ? isAr
            ? 'تم بناء وحفظ الاستراتيجية في مكتبتك وجاهزة للباك تست!'
            : 'Strategy compiled and saved to your library!'
          : isAr
            ? 'تم تحويل النص إلى قواعد JSON مدقّقة بنجاح.'
            : 'Compiled into schema-validated Builder JSON.',
        'success',
      );
    } catch (e) {
      notify(userMessage(e), 'danger');
    } finally {
      setBuilderLoading(false);
    }
  };

  const ov = overview.data;

  return (
    <Page>
      <div dir={isAr ? 'rtl' : 'ltr'} className="flex flex-col gap-5">
        <PageHeader
          title={isAr ? 'محرك GOLD APEX v5.06 الحي' : 'GOLD APEX v5.06 Live Hub'}
          description={
            isAr
              ? 'إشارات حية مخصصة لحسابك مع TreeSHAP، خيارات Multi-TP، رادار الفرص القريبة، ومحاكاة What-If. للتحليل ودعم القرار فقط.'
              : 'Personalized live GOLD APEX signals with exact TreeSHAP drivers, Multi-TP options, Near-Miss Radar, and What-If simulation.'
          }
          meta={
            <div className="flex flex-wrap items-center gap-2">
              {ov && (
                <Badge tone={ov.heartbeat_stale ? 'warning' : 'up'}>
                  <Activity className="size-3" />
                  {ov.heartbeat_stale
                    ? isAr
                      ? 'الـ VPS متأخر'
                      : 'VPS heartbeat stale'
                    : isAr
                      ? `متصل (${ov.heartbeat_age_seconds ?? 0}ث)`
                      : `VPS live (${ov.heartbeat_age_seconds ?? 0}s)`}
                </Badge>
              )}
              <SegmentedControl
                label="Display language"
                size="sm"
                value={lang}
                options={[
                  { value: 'ar', label: 'العربية' },
                  { value: 'en', label: 'EN' },
                ]}
                onChange={(v) => setLang(v as 'ar' | 'en')}
              />
              <Button size="sm" variant="ghost" icon={RefreshCw} onClick={reloadAll}>
                {isAr ? 'تحديث' : 'Refresh'}
              </Button>
            </div>
          }
        />

        <ExperimentalNotice lang={lang} />

        {/* Top KPI Strip */}
        {ov && (
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-line bg-surface p-4">
              <Stat
                label={isAr ? 'الأصول المفعّلة' : 'Active Symbols'}
                value={ov.active_symbols.join(', ')}
              />
            </div>
            <div className="rounded-xl border border-line bg-surface p-4">
              <Stat
                label={isAr ? 'الصفقات النشطة الآن' : 'Live Open Setups'}
                value={<span className="num">{ov.open_setups_count}</span>}
              />
            </div>
            <div className="rounded-xl border border-line bg-surface p-4">
              <Stat
                label={isAr ? 'السجل الموثّق (PF / R)' : 'Verified Track Record'}
                value={
                  <span className="num">
                    PF {ov.closed_summary.profit_factor ?? '—'} · {ov.closed_summary.total_r >= 0 ? '+' : ''}
                    {formatNumber(ov.closed_summary.total_r, 2)}R
                  </span>
                }
              />
            </div>
            <div className="rounded-xl border border-line bg-surface p-4">
              <Stat
                label={isAr ? 'حالة الاشتراك' : 'Subscription Access'}
                value={
                  <Badge tone={ov.entitled ? 'up' : 'warning'}>
                    {ov.entitled ? (isAr ? 'مفعّل بالكامل' : 'Full Live Access') : isAr ? 'معاينة فقط' : 'Preview Mode'}
                  </Badge>
                }
              />
            </div>
          </div>
        )}

        {/* Section Tabs */}
        <div className="overflow-x-auto">
          <SegmentedControl
            label="APEX sections"
            size="md"
            value={tab}
            options={[
              { value: 'live', label: isAr ? 'الإشارات الحية والسجل' : 'Live Signals & History' },
              { value: 'radar', label: isAr ? 'رادار الفرص و What-If' : 'Radar & What-If' },
              { value: 'dna', label: isAr ? 'ملف المتداول وحاسبة 1K' : 'Trader DNA & Sizing' },
              { value: 'builder', label: isAr ? 'باني الاستراتيجيات AI' : 'AI Strategy Builder' },
            ]}
            onChange={(v) =>
              setParams(
                (prev) => {
                  const next = new URLSearchParams(prev);
                  if (v === 'live') next.delete('tab');
                  else next.set('tab', v);
                  return next;
                },
                { replace: true },
              )
            }
          />
        </div>

        {/* TAB 1: LIVE SIGNALS & VERIFIED TRACK RECORD */}
        {tab === 'live' && (
          <div className="flex flex-col gap-5">
            <Panel
              title={isAr ? 'الصفقات والإشارات المفتوحة الآن' : 'Active Live Setups'}
              meta={
                <span className="text-xs text-fg-3">
                  {openSetups.data ? `${openSetups.data.total} ${isAr ? 'صفقة' : 'active'}` : ''}
                </span>
              }
            >
              {openSetups.status === 'loading' ? (
                <Loading label="Loading live setups">
                  <SkeletonRows rows={3} />
                </Loading>
              ) : openSetups.status === 'error' && !openSetups.data ? (
                <ErrorState error={openSetups.error} onRetry={openSetups.reload} compact />
              ) : !openSetups.data?.items.length ? (
                <EmptyState
                  title={isAr ? 'لا توجد صفقات مفتوحة حالياً' : 'No active setups right now'}
                  description={
                    isAr
                      ? 'بمجرد تحقق شروط أي ركيزة من ركائز GOLD APEX الـ 17 ستظهر هنا وتصلك فوراً على بوت التيليغرام الشخصي.'
                      : 'As soon as any of the 17 GOLD APEX pillars triggers on a closed bar, it appears here and on your personal Telegram bot.'
                  }
                />
              ) : (
                <div className="flex flex-col gap-4">
                  {openSetups.data.items.map((setup) => (
                    <SetupCard key={setup.setup_id} setup={setup} lang={lang} timeZone={timeZone} />
                  ))}
                </div>
              )}
            </Panel>

            <Panel
              title={isAr ? 'السجل الموثّق للصفقات المغلقة' : 'Verified Closed Track Record'}
              meta={
                closedSetups.data && (
                  <span className="num text-xs text-fg-2">
                    {closedSetups.data.summary.trades} {isAr ? 'صفقة' : 'trades'} · WR{' '}
                    {formatNumber(closedSetups.data.summary.win_rate_pct, 1)}% · PF{' '}
                    {closedSetups.data.summary.profit_factor ?? '—'}
                  </span>
                )
              }
              flush
            >
              {closedSetups.status === 'loading' ? (
                <SkeletonRows rows={4} className="p-4" />
              ) : !closedSetups.data?.items.length ? (
                <EmptyState
                  title={isAr ? 'لا توجد صفقات مغلقة مسجّلة بعد' : 'No closed trades recorded yet'}
                  description={
                    isAr
                      ? 'سيظهر سجل الأداء الحقيقي لكل صفقة مغلقة هنا بشفافية تامة.'
                      : 'Verified closed trade outcomes will appear here automatically.'
                  }
                  compact
                />
              ) : (
                <TableRegion label="Closed APEX trades">
                  <thead>
                    <tr>
                      <Th>{isAr ? 'الأصل' : 'Symbol'}</Th>
                      <Th>{isAr ? 'الركيزة' : 'Pillar'}</Th>
                      <Th>{isAr ? 'الاتجاه' : 'Side'}</Th>
                      <Th numeric>{isAr ? 'الدخول' : 'Entry'}</Th>
                      <Th numeric>{isAr ? 'الإغلاق' : 'Exit'}</Th>
                      <Th numeric>R</Th>
                      <Th>{isAr ? 'السبب' : 'Reason'}</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {closedSetups.data.items.map((s) => (
                      <tr key={s.setup_id}>
                        <Td>{s.symbol}</Td>
                        <Td>{isAr ? (s.pillar_title_ar ?? s.pillar) : (s.pillar_title_en ?? s.pillar)}</Td>
                        <Td>
                          <Badge tone={s.direction === 'buy' ? 'up' : 'down'}>
                            {s.direction === 'buy' ? (isAr ? 'شراء' : 'BUY') : isAr ? 'بيع' : 'SELL'}
                          </Badge>
                        </Td>
                        <Td numeric>{s.entry_price != null ? formatNumber(s.entry_price, 2) : '—'}</Td>
                        <Td numeric>{s.exit_price != null ? formatNumber(s.exit_price, 2) : '—'}</Td>
                        <Td
                          numeric
                          className={
                            (s.realized_r ?? 0) > 0
                              ? 'text-up'
                              : (s.realized_r ?? 0) < 0
                                ? 'text-down'
                                : ''
                          }
                        >
                          {s.realized_r != null
                            ? `${s.realized_r >= 0 ? '+' : ''}${formatNumber(s.realized_r, 2)}R`
                            : '—'}
                        </Td>
                        <Td className="text-fg-2">{s.exit_reason ?? '—'}</Td>
                      </tr>
                    ))}
                  </tbody>
                </TableRegion>
              )}
            </Panel>
          </div>
        )}

        {/* TAB 2: NEAR-MISS RADAR & WHAT-IF SIMULATOR */}
        {tab === 'radar' && (
          <div className="grid gap-5 lg:grid-cols-2">
            <Panel
              title={isAr ? 'رادار الفرص القريبة (Near-Miss Radar)' : 'Near-Miss Radar'}
              meta={
                radar.data && (
                  <span className="num text-xs text-fg-2">
                    {radar.data.symbol} · {formatNumber(radar.data.close_price, 2)}
                  </span>
                )
              }
            >
              {radar.status === 'loading' ? (
                <SkeletonRows rows={4} />
              ) : radar.status === 'error' ? (
                <ErrorState error={radar.error} onRetry={radar.reload} compact />
              ) : !radar.data?.data?.near_misses?.length ? (
                <EmptyState
                  icon={RadarIcon}
                  title={isAr ? 'لا توجد فرص قريبة في آخر لقطة رادار' : 'No near-miss triggers right now'}
                  description={
                    isAr
                      ? 'يرسل الـ VPS تحديث رادار كل 5 دقائق بالركائز الأقرب للتفعيل.'
                      : 'The VPS pushes a fresh Near-Miss Radar snapshot every 5 minutes.'
                  }
                  compact
                />
              ) : (
                <div className="flex flex-col gap-2.5">
                  {radar.data.data.near_misses.map((nm, i) => (
                    <div
                      key={`${nm.pillar}-${i}`}
                      className="flex flex-col gap-1 rounded-lg border border-line bg-inset p-3 text-xs"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <strong className="text-sm text-fg">{nm.pillar}</strong>
                        <Badge tone={nm.direction === 'buy' ? 'up' : 'down'}>
                          {nm.direction === 'buy' ? (isAr ? 'شراء' : 'BUY') : isAr ? 'بيع' : 'SELL'}
                        </Badge>
                      </div>
                      <div className="flex flex-wrap gap-3 text-fg-2">
                        {nm.trigger_price != null && (
                          <span>
                            {isAr ? 'سعر التفعيل:' : 'Trigger:'}{' '}
                            <strong className="num text-fg">{formatNumber(nm.trigger_price, 2)}</strong>
                          </span>
                        )}
                        {nm.distance_usd != null && (
                          <span>
                            {isAr ? 'المسافة:' : 'Distance:'}{' '}
                            <strong className="num">${formatNumber(nm.distance_usd, 2)}</strong>
                          </span>
                        )}
                      </div>
                      <p className="text-fg-3">{isAr ? nm.condition_ar : nm.condition_en}</p>
                    </div>
                  ))}
                </div>
              )}
            </Panel>

            <Panel
              title={isAr ? 'محاكي ماذا لو؟ (What-If Price Simulator)' : 'Interactive What-If Simulator'}
              meta={<Sparkles className="size-4 text-accent" />}
            >
              <div className="flex flex-col gap-3">
                <p className="text-xs text-fg-2">
                  {isAr
                    ? 'اختبر أي سعر إغلاق افتراضي للذهب لمعرفة الركائز التي ستتفعّل فوراً.'
                    : 'Test any hypothetical close price to see which GOLD APEX pillars would activate.'}
                </p>
                <div className="flex items-end gap-2">
                  <Field label={isAr ? 'سعر الإغلاق الافتراضي (XAUUSD)' : 'Hypothetical Close (XAUUSD)'} className="flex-1">
                    {({ id }) => (
                      <Input
                        id={id}
                        type="number"
                        step="0.5"
                        value={whatIfPrice}
                        onChange={(e) => setWhatIfPrice(e.target.value)}
                      />
                    )}
                  </Field>
                  <Button loading={whatIfLoading} icon={Sparkles} onClick={runWhatIf}>
                    {isAr ? 'اختبر السيناريو' : 'Simulate'}
                  </Button>
                </div>

                {whatIfRes && (
                  <div className="flex flex-col gap-2 rounded-lg border border-line bg-inset p-3 text-xs">
                    <p className="text-sm font-medium text-fg">
                      {isAr ? whatIfRes.summary_ar : whatIfRes.summary_en}
                    </p>
                    {whatIfRes.scenarios.map((sc, i) => (
                      <div
                        key={`${sc.pillar ?? i}`}
                        className="flex items-center justify-between gap-2 rounded-md border border-line bg-surface px-2.5 py-1.5"
                      >
                        <span className="font-medium text-fg">{sc.pillar}</span>
                        <Badge tone={sc.would_trigger ? 'up' : 'neutral'}>
                          {sc.would_trigger
                            ? isAr
                              ? 'تتفعّل الشروط'
                              : 'Would Trigger'
                            : isAr
                              ? 'قريب'
                              : 'Watch'}
                        </Badge>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </Panel>
          </div>
        )}

        {/* TAB 3: TRADER DNA ONBOARDING WIZARD & $1K RISK PREVIEW */}
        {tab === 'dna' && (
          <div className="grid gap-5 lg:grid-cols-2">
            <Panel
              title={isAr ? 'ملف المتداول الشخصي (Trader DNA)' : 'Trader DNA Onboarding & Telegram Filter'}
              meta={<SlidersHorizontal className="size-4 text-accent" />}
            >
              <div className="flex flex-col gap-3">
                <div className="grid grid-cols-2 gap-3">
                  <Field label={isAr ? 'رصيد الحساب ($)' : 'Account Balance ($)'}>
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
                        ? 'وضع الحماية التلقائي للحسابات الصغيرة ($1K Auto-Grad) مفعّل: يحذّرك تلقائياً عند تجاوز الستوب $70 أو مخاطرة 7.5%.'
                        : 'Micro-Account Auto-Graduation ($1K Edition) active: warns automatically if stop > $70 or min-lot risk > 7.5%.'}
                    </span>
                  </div>
                )}

                <div className="grid grid-cols-2 gap-3">
                  <Field label={isAr ? 'أسلوب التداول' : 'Trading Style'}>
                    {({ id }) => (
                      <Select
                        id={id}
                        value={dnaForm.style}
                        onChange={(e) => setDnaForm((f) => ({ ...f, style: e.target.value as ApexTraderStyle }))}
                      >
                        <option value="scalp">{isAr ? 'سكالبينغ سريع' : 'Scalp'}</option>
                        <option value="intraday_balanced">{isAr ? 'يومي متوازن (موصى به)' : 'Intraday Balanced'}</option>
                        <option value="selective_trend">{isAr ? 'اتجاهي انتقائي' : 'Selective Trend'}</option>
                      </Select>
                    )}
                  </Field>
                  <Field label={isAr ? 'خطة الأهداف المفضلة' : 'Preferred Multi-TP'}>
                    {({ id }) => (
                      <Select
                        id={id}
                        value={dnaForm.tp_preference}
                        onChange={(e) => setDnaForm((f) => ({ ...f, tp_preference: e.target.value as ApexTpChoice }))}
                      >
                        <option value="conservative">{isAr ? 'محافظ (1R سريع)' : 'Conservative (1R)'}</option>
                        <option value="balanced">{isAr ? 'متوازن v5.06 الرسمي' : 'Balanced v5.06 Official'}</option>
                        <option value="runner">{isAr ? 'طويل النفس (Runner)' : 'Runner (EOD Tail)'}</option>
                      </Select>
                    )}
                  </Field>
                </div>

                <div className="grid grid-cols-3 gap-3">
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
                  <Field label={isAr ? 'حد الخسارة اليومي %' : 'Daily Loss %'}>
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
                  <Field label={isAr ? 'تحمّل المخاطرة' : 'Risk Tolerance'}>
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
                  <Field label={isAr ? 'فلتر بوت التيليغرام الشخصي' : 'Personal Telegram Filter'}>
                    {({ id }) => (
                      <Select
                        id={id}
                        value={dnaForm.notify_mode}
                        onChange={(e) =>
                          setDnaForm((f) => ({ ...f, notify_mode: e.target.value as ApexNotifyMode }))
                        }
                      >
                        <option value="all">{isAr ? 'كل الإشارات مع درجة التوافق' : 'All signals + Fit Score'}</option>
                        <option value="matched_only">{isAr ? 'المطابقة لملفي فقط' : 'Matched to my DNA only'}</option>
                      </Select>
                    )}
                  </Field>
                  <Field label={isAr ? 'أقل درجة توافق للفلترة' : 'Min Fit Score (0–100)'}>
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
                  label={isAr ? 'إرسال تحديثات الصفقات المفتوحة (TP1 / تعادل / تتبع)' : 'Send live open-trade updates (TP1 / BE / Trail)'}
                />

                <Button loading={dnaSaving} onClick={saveDna}>
                  {isAr ? 'حفظ ملف المتداول الشخصي' : 'Save Trader DNA Profile'}
                </Button>
              </div>
            </Panel>

            <Panel
              title={isAr ? 'معاينة اللوت والمخاطرة المباشرة' : 'Live Lot & Fit Score Simulator'}
              meta={<ShieldCheck className="size-4 text-up" />}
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
                        <option value="buy">{isAr ? 'شراء' : 'BUY'}</option>
                        <option value="sell">{isAr ? 'بيع' : 'SELL'}</option>
                      </Select>
                    )}
                  </Field>
                  <Field label={isAr ? 'سعر الدخول' : 'Entry'}>
                    {({ id }) => (
                      <Input id={id} type="number" value={previewEntry} onChange={(e) => setPreviewEntry(e.target.value)} />
                    )}
                  </Field>
                  <Field label={isAr ? 'وقف الخسارة' : 'Stop Loss'}>
                    {({ id }) => (
                      <Input id={id} type="number" value={previewSl} onChange={(e) => setPreviewSl(e.target.value)} />
                    )}
                  </Field>
                </div>
                <Button variant="secondary" loading={previewLoading} onClick={runPreview}>
                  {isAr ? 'احسب اللوت والتوافق لحسابي' : 'Calculate Optimal Lot & Fit Score'}
                </Button>

                {riskPreview && (
                  <div className="flex flex-col gap-3 rounded-lg border border-line bg-inset p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="text-sm font-semibold text-fg">
                        {isAr ? 'النتيجة المخصصة لحسابك' : 'Personalized Sizing Result'}
                      </span>
                      <Badge tone={FIT_TONE[riskPreview.personal_plan.fit_grade]}>
                        {riskPreview.personal_plan.fit_score}/100 · {riskPreview.personal_plan.fit_grade}
                      </Badge>
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                      <div>
                        <span className="text-fg-3">{isAr ? 'اللوت الأمثل' : 'Optimal Lot'}</span>
                        <p className="num text-base font-bold text-accent">
                          {formatNumber(riskPreview.personal_plan.recommended_lots, 2)}
                        </p>
                      </div>
                      <div>
                        <span className="text-fg-3">{isAr ? 'المخاطرة ($)' : 'Risk ($)'}</span>
                        <p className="num text-base font-bold text-fg">
                          ${formatNumber(riskPreview.personal_plan.effective_risk_usd, 2)}
                        </p>
                      </div>
                      <div>
                        <span className="text-fg-3">{isAr ? 'المخاطرة (%)' : 'Risk (%)'}</span>
                        <p className="num text-base font-bold text-fg">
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
        )}

        {/* TAB 4: AI STRATEGY BUILDER (TEXT -> VALIDATED BUILDER JSON -> 1-CLICK BACKTEST) */}
        {tab === 'builder' && (
          <Panel
            title={isAr ? 'باني الاستراتيجيات من النص (AI Strategy Builder)' : 'AI Strategy Builder (Text to Backtest)'}
            meta={<Wand2 className="size-4 text-accent" />}
          >
            <div className="flex flex-col gap-4">
              <p className="text-sm text-fg-2">
                {isAr
                  ? 'اكتب فكرة استراتيجيتك بالعربية أو الإنجليزية (مثل تقاطع EMA، شروط RSI، بولينجر، دونتشيان، ADX، VWAP، أو حجم التداول) وسيقوم المحرك بتحويلها فوراً إلى استراتيجية مدقّقة جاهزة للباك تست والمقارنة مع GOLD APEX.'
                  : 'Describe your trading idea in Arabic or English and compile it directly into a schema-validated custom strategy ready for 1-click Backtest & Strategy Audit.'}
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
                  {isAr ? 'توليد وفحص القواعد' : 'Compile & Validate'}
                </Button>
                <Button
                  variant="secondary"
                  icon={FlaskConical}
                  loading={builderLoading}
                  onClick={() => {
                    setBuilderSave(true);
                    void runStrategyBuilder(true);
                  }}
                >
                  {isAr ? 'حفظ في مكتبتي للباك تست' : 'Save to My Library'}
                </Button>
                {builderResult?.saved_strategy_id && (
                  <Link
                    to="/backtests"
                    className="text-sm font-medium text-accent underline underline-offset-2"
                  >
                    {isAr ? 'فتح صفحة الباك تست الآن ←' : 'Open Backtests →'}
                  </Link>
                )}
              </div>

              {builderResult && (
                <div className="flex flex-col gap-3 rounded-xl border border-line bg-inset p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <strong className="text-sm text-fg">{builderResult.name}</strong>
                    <div className="flex items-center gap-2">
                      <Badge tone={builderResult.valid ? 'up' : 'danger'}>
                        {builderResult.valid ? (isAr ? 'مدقّقة 100%' : 'Schema Valid') : 'Invalid'}
                      </Badge>
                      <Badge tone="neutral">{builderResult.compiler}</Badge>
                      {builderSave && builderResult.saved_strategy_key && (
                        <Badge tone="accent">{builderResult.saved_strategy_key}</Badge>
                      )}
                    </div>
                  </div>
                  <p className="text-sm text-fg-2">
                    {isAr ? builderResult.explanation_ar : builderResult.explanation_en}
                  </p>
                  <pre className="max-h-64 overflow-auto rounded-lg border border-line bg-surface p-3 text-xs text-fg-2">
                    {JSON.stringify(builderResult.definition, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          </Panel>
        )}
      </div>
    </Page>
  );
}
