import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/segment_label.dart';
import '../data/apex_repository.dart';
import '../models/apex_models.dart';
import '../view_models/apex_providers.dart';
import '../widgets/experimental_notice.dart';

enum _ApexTab { signals, radar, dna }

/// GOLD APEX v5.06 — Mobile Hub Screen (Live Signals, Multi-TP, TreeSHAP,
/// Near-Miss Radar + What-If, Trader DNA Onboarding & AI Strategy Builder).
class ApexHubScreen extends ConsumerStatefulWidget {
  const ApexHubScreen({super.key});

  @override
  ConsumerState<ApexHubScreen> createState() => _ApexHubScreenState();
}

class _ApexHubScreenState extends ConsumerState<ApexHubScreen> {
  _ApexTab _tab = _ApexTab.signals;

  Future<void> _refreshAll() async {
    ref.invalidate(apexOverviewProvider);
    ref.invalidate(apexOpenSetupsProvider);
    ref.invalidate(apexClosedSetupsProvider);
    ref.invalidate(apexRadarProvider);
    ref.invalidate(apexTraderProfileProvider);
  }

  @override
  Widget build(BuildContext context) {
    final ar = Localizations.localeOf(context).languageCode == 'ar';
    final gutter = AppSpacing.gutter(context);
    final overview = ref.watch(apexOverviewProvider).valueOrNull;

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(
              title: 'GOLD APEX v5.06',
              back: const PageBackButton(),
              icon: Icons.auto_awesome_outlined,
              actions: [
                IconButton(
                  tooltip: ar ? 'تحديث' : 'Refresh',
                  constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
                  icon: Icon(Icons.refresh_rounded, color: context.colors.fg),
                  onPressed: _refreshAll,
                ),
              ],
            ),
            Padding(
              padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.xs),
              child: ApexExperimentalNotice(arabic: ar),
            ),
            if (overview != null)
              Padding(
                padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.xs),
                child: _StatusStrip(overview: overview, arabic: ar),
              ),
            Padding(
              padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.sm),
              child: SegmentedButton<_ApexTab>(
                showSelectedIcon: false,
                segments: [
                  ButtonSegment(
                    value: _ApexTab.signals,
                    icon: const Icon(Icons.bolt_rounded),
                    label: SegmentLabel(ar ? 'الإشارات' : 'Signals'),
                  ),
                  ButtonSegment(
                    value: _ApexTab.radar,
                    icon: const Icon(Icons.radar_rounded),
                    label: SegmentLabel(ar ? 'الرادار' : 'Radar'),
                  ),
                  ButtonSegment(
                    value: _ApexTab.dna,
                    icon: const Icon(Icons.tune_rounded),
                    label: SegmentLabel(ar ? 'ملفي & AI' : 'DNA & AI'),
                  ),
                ],
                selected: {_tab},
                onSelectionChanged: (sel) {
                  AppHaptics.selection();
                  setState(() => _tab = sel.first);
                },
              ),
            ),
            Expanded(
              child: RefreshIndicator(
                color: context.colors.accent,
                onRefresh: _refreshAll,
                child: switch (_tab) {
                  _ApexTab.signals => _SignalsTab(arabic: ar),
                  _ApexTab.radar => _RadarTab(arabic: ar),
                  _ApexTab.dna => _DnaAndBuilderTab(arabic: ar),
                },
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _StatusStrip extends StatelessWidget {
  const _StatusStrip({required this.overview, required this.arabic});

  final ApexOverview overview;
  final bool arabic;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final onlineColor = overview.vpsOnline ? c.up : c.warning;
    final summary = overview.closedSummary;
    return Wrap(
      spacing: AppSpacing.xs,
      runSpacing: AppSpacing.xxs,
      children: [
        _TagChip(
          label: overview.vpsOnline
              ? (arabic ? 'VPS متصل حي' : 'VPS Live')
              : (arabic ? 'VPS بانتظار نبضة' : 'VPS Standby'),
          color: onlineColor,
          bg: overview.vpsOnline ? c.upSoft : c.warningSoft,
        ),
        _TagChip(
          label: 'v${overview.engineVersion}',
          color: c.accent,
          bg: c.accentSoft,
        ),
        _TagChip(
          label: arabic
              ? 'مفتوحة: ${overview.openSetupsCount} · مغلقة: ${summary.trades}'
              : 'Open: ${overview.openSetupsCount} · Closed: ${summary.trades}',
          color: c.fg2,
          bg: c.inset,
        ),
        if (summary.trades > 0)
          _TagChip(
            label:
                'WR ${summary.winRatePct.toStringAsFixed(1)}% · ${summary.totalR >= 0 ? '+' : ''}${summary.totalR.toStringAsFixed(2)}R',
            color: summary.totalR >= 0 ? c.up : c.down,
            bg: summary.totalR >= 0 ? c.upSoft : c.downSoft,
          ),
      ],
    );
  }
}

class _SignalsTab extends ConsumerWidget {
  const _SignalsTab({required this.arabic});

  final bool arabic;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final gutter = AppSpacing.gutter(context);
    final openAsync = ref.watch(apexOpenSetupsProvider);
    final closedAsync = ref.watch(apexClosedSetupsProvider);
    final overview = ref.watch(apexOverviewProvider).valueOrNull;

    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
      children: [
        if (overview != null && !overview.entitled) ...[
          AppCard(
            color: context.colors.accentSoft,
            child: Row(
              children: [
                Icon(Icons.lock_outline_rounded, color: context.colors.accent),
                const SizedBox(width: AppSpacing.sm),
                Expanded(
                  child: Text(
                    arabic
                        ? 'الإشارات الحية مخصّصة للمشتركين. السجل التاريخي المغلق متاح بالكامل أدناه بشفافية تامة.'
                        : 'Live signals require an active subscription. Verified closed track record is fully open below.',
                    style: context.textTheme.bodySmall!.copyWith(color: context.colors.fg),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.md),
        ],
        Text(
          arabic ? 'الإشارات الحية والمفتوحة' : 'Live & Open Setups',
          style: context.textTheme.titleMedium,
        ),
        const SizedBox(height: AppSpacing.xs),
        openAsync.when(
          loading: () => const Padding(
            padding: EdgeInsets.symmetric(vertical: AppSpacing.lg),
            child: Center(child: CircularProgressIndicator()),
          ),
          error: (e, _) => AppCard(
            child: Text(arabic ? 'تعذّر تحميل الإشارات: $e' : 'Failed to load setups: $e'),
          ),
          data: (setups) {
            if (setups.isEmpty) {
              return AppCard(
                child: Text(
                  arabic
                      ? 'لا توجد صفقات مفتوحة حالياً على XAUUSD. راجع تبويب الرادار لمتابعة الفرص القريبة.'
                      : 'No active XAUUSD setups right now. Check the Radar tab for near-miss opportunities.',
                  style: context.textTheme.bodyMedium,
                ),
              );
            }
            return Column(
              children: [
                for (final setup in setups) ...[
                  _ApexSetupCard(setup: setup, arabic: arabic),
                  const SizedBox(height: AppSpacing.sm),
                ],
              ],
            );
          },
        ),
        const SizedBox(height: AppSpacing.md),
        Text(
          arabic ? 'السجل التاريخي الموثّق (الصفقات المغلقة)' : 'Verified Closed Track Record',
          style: context.textTheme.titleMedium,
        ),
        const SizedBox(height: AppSpacing.xs),
        closedAsync.when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (e, _) => AppCard(child: Text('$e')),
          data: (closed) {
            if (closed.isEmpty) {
              return AppCard(
                child: Text(
                  arabic ? 'لم تُغلق صفقات حيّة بعد في السجل.' : 'No closed live trades recorded yet.',
                  style: context.textTheme.bodySmall,
                ),
              );
            }
            return Column(
              children: [
                for (final item in closed) ...[
                  _ClosedSetupRow(setup: item, arabic: arabic),
                  const SizedBox(height: AppSpacing.xs),
                ],
              ],
            );
          },
        ),
        const SizedBox(height: AppSpacing.lg),
        const NotAdviceNotice(),
      ],
    );
  }
}

class _ApexSetupCard extends StatefulWidget {
  const _ApexSetupCard({required this.setup, required this.arabic});

  final ApexSetup setup;
  final bool arabic;

  @override
  State<_ApexSetupCard> createState() => _ApexSetupCardState();
}

class _ApexSetupCardState extends State<_ApexSetupCard> {
  String _selectedTp = 'balanced';

  @override
  void initState() {
    super.initState();
    _selectedTp = widget.setup.personalPlan?.recommendedTpChoice ??
        widget.setup.multiTp?.officialChoice ??
        'balanced';
  }

  @override
  Widget build(BuildContext context) {
    final s = widget.setup;
    final ar = widget.arabic;
    final c = context.colors;
    final text = context.textTheme;
    final dirColor = s.isBuy ? c.up : c.down;
    final dirBg = s.isBuy ? c.upSoft : c.downSoft;
    final plan = s.personalPlan;
    final tpOptions = s.multiTp?.options ?? const <ApexMultiTpOption>[];
    ApexMultiTpOption? activeTp;
    for (final opt in tpOptions) {
      if (opt.choice == _selectedTp) {
        activeTp = opt;
        break;
      }
    }
    activeTp ??= tpOptions.isNotEmpty ? tpOptions.first : null;

    return AppCard(
      highlight: !s.locked,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              _TagChip(label: s.direction.toUpperCase(), color: dirColor, bg: dirBg),
              const SizedBox(width: AppSpacing.xs),
              Expanded(
                child: Text('${s.symbol} · ${s.pillarTitle(arabic: ar)}', style: text.titleSmall),
              ),
              if (plan != null)
                _TagChip(
                  label: 'Fit ${plan.fitScore}/100',
                  color: plan.fitScore >= 75 ? c.up : (plan.fitScore >= 50 ? c.warning : c.danger),
                  bg: plan.fitScore >= 75 ? c.upSoft : (plan.fitScore >= 50 ? c.warningSoft : c.dangerSoft),
                ),
            ],
          ),
          const SizedBox(height: AppSpacing.xs),
          Text(
            '${s.state.toUpperCase()}${s.percentileScore != null ? ' · Score ${(s.percentileScore! * 100).toStringAsFixed(1)}%' : ''}${s.threshold != null ? ' / ${(s.threshold! * 100).toStringAsFixed(1)}%' : ''}',
            style: context.type.numSmall,
          ),
          if (s.locked) ...[
            const SizedBox(height: AppSpacing.sm),
            Row(
              children: [
                Icon(Icons.lock_rounded, size: AppSizes.iconSm, color: c.accent),
                const SizedBox(width: AppSpacing.xs),
                Expanded(
                  child: Text(
                    ar
                        ? 'تفاصيل الدخول، الستوب، اللوت الشخصي، وخيارات Multi-TP مقفلة للمشتركين.'
                        : 'Entry, stop, personal lot size, and Multi-TP levels are unlocked for subscribers.',
                    style: text.bodySmall,
                  ),
                ),
              ],
            ),
          ] else ...[
            const SizedBox(height: AppSpacing.sm),
            Row(
              children: [
                Expanded(child: _PriceStat(label: ar ? 'الدخول' : 'Entry', value: s.entryPrice?.toStringAsFixed(2) ?? '—')),
                Expanded(
                  child: _PriceStat(
                    label: ar ? 'الستوب' : 'Stop Loss',
                    value: s.activeSl?.toStringAsFixed(2) ?? '—',
                    color: c.down,
                  ),
                ),
                Expanded(
                  child: _PriceStat(
                    label: ar ? 'الهدف' : 'Take Profit',
                    value: (activeTp?.tp1Price ?? s.tpPrice)?.toStringAsFixed(2) ?? '—',
                    color: c.up,
                  ),
                ),
              ],
            ),
            if (plan != null) ...[
              const SizedBox(height: AppSpacing.sm),
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(AppSpacing.sm),
                decoration: BoxDecoration(
                  color: c.inset,
                  borderRadius: AppRadii.field,
                  border: Border.all(color: c.hairline),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      ar
                          ? 'اللوت المقترح: ${plan.recommendedLots.toStringAsFixed(2)} لوت · المخاطرة: \$${plan.effectiveRiskUsd.toStringAsFixed(2)} (${plan.effectiveRiskPct.toStringAsFixed(2)}%)'
                          : 'Optimal Lot: ${plan.recommendedLots.toStringAsFixed(2)} · Risk: \$${plan.effectiveRiskUsd.toStringAsFixed(2)} (${plan.effectiveRiskPct.toStringAsFixed(2)}%)',
                      style: context.type.numSmall.copyWith(color: c.fg),
                    ),
                    if (plan.isMicroAccount)
                      Padding(
                        padding: const EdgeInsets.only(top: AppSpacing.xxs),
                        child: Text(
                          ar
                              ? 'حساب \$1K Auto-Grad (${plan.microGraduationPct.toStringAsFixed(0)}%)'
                              : '\$1K Auto-Grad (${plan.microGraduationPct.toStringAsFixed(0)}%)',
                          style: text.labelSmall!.copyWith(color: c.accent),
                        ),
                      ),
                    for (final warn in plan.warnings(arabic: ar))
                      Padding(
                        padding: const EdgeInsets.only(top: AppSpacing.xxs),
                        child: Text('⚠ $warn', style: text.bodySmall!.copyWith(color: c.warning)),
                      ),
                  ],
                ),
              ),
            ],
            if (tpOptions.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.sm),
              Text(ar ? 'اختر أسلوب الهدف (Multi-TP):' : 'Choose Multi-TP Profile:', style: text.labelMedium),
              const SizedBox(height: AppSpacing.xxs),
              Wrap(
                spacing: AppSpacing.xs,
                runSpacing: AppSpacing.xxs,
                children: [
                  for (final opt in tpOptions)
                    ChoiceChip(
                      label: Text('${opt.label(arabic: ar)} (${opt.tp1R.toStringAsFixed(1)}R)'),
                      selected: opt.choice == _selectedTp,
                      showCheckmark: false,
                      onSelected: (_) {
                        AppHaptics.selection();
                        setState(() => _selectedTp = opt.choice);
                      },
                    ),
                ],
              ),
              if (activeTp != null)
                Padding(
                  padding: const EdgeInsets.only(top: AppSpacing.xxs),
                  child: Text(
                    'TP1 ${activeTp.tp1Price.toStringAsFixed(2)} (${activeTp.tp1R.toStringAsFixed(1)}R)${activeTp.tp2Price != null ? ' · TP2 ${activeTp.tp2Price!.toStringAsFixed(2)}' : ''} — ${activeTp.summary(arabic: ar)}',
                    style: text.bodySmall,
                  ),
                ),
            ],
            if (s.shapFactors.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.sm),
              Text(ar ? 'أهم أسباب الذكاء الاصطناعي (TreeSHAP):' : 'Top AI Drivers (TreeSHAP):', style: text.labelMedium),
              const SizedBox(height: AppSpacing.xxs),
              Wrap(
                spacing: AppSpacing.xs,
                runSpacing: AppSpacing.xxs,
                children: [
                  for (final f in s.shapFactors.take(6))
                    _TagChip(
                      label: '${f.isPositive ? '+' : '−'} ${f.label(arabic: ar)}',
                      color: f.isPositive ? c.up : c.warning,
                      bg: f.isPositive ? c.upSoft : c.warningSoft,
                    ),
                ],
              ),
            ],
            if (s.explanation(arabic: ar) case final narrative?) ...[
              const SizedBox(height: AppSpacing.sm),
              Text(narrative, style: text.bodyMedium),
            ],
            if (s.updates.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.sm),
              Text(ar ? 'تحديثات الصفقة:' : 'Trade Timeline:', style: text.labelMedium),
              for (final ev in s.updates.take(4))
                Padding(
                  padding: const EdgeInsets.only(top: AppSpacing.xxs),
                  child: Text('• ${ev.kind}${ev.note != null ? ': ${ev.note}' : ''}', style: text.bodySmall),
                ),
            ],
          ],
        ],
      ),
    );
  }
}

class _ClosedSetupRow extends StatelessWidget {
  const _ClosedSetupRow({required this.setup, required this.arabic});

  final ApexSetup setup;
  final bool arabic;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final r = setup.realizedR ?? 0;
    final positive = r >= 0;
    return AppCard(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: Row(
        children: [
          _TagChip(
            label: setup.direction.toUpperCase(),
            color: setup.isBuy ? c.up : c.down,
            bg: setup.isBuy ? c.upSoft : c.downSoft,
          ),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('${setup.symbol} · ${setup.pillarTitle(arabic: arabic)}', style: context.textTheme.titleSmall),
                Text(
                  arabic
                      ? 'النتيجة: ${setup.exitReason ?? setup.state}'
                      : 'Exit: ${setup.exitReason ?? setup.state}',
                  style: context.textTheme.bodySmall,
                ),
              ],
            ),
          ),
          Text(
            '${positive ? '+' : ''}${r.toStringAsFixed(2)}R',
            style: context.type.num.copyWith(color: positive ? c.up : c.down),
          ),
        ],
      ),
    );
  }
}

class _RadarTab extends ConsumerStatefulWidget {
  const _RadarTab({required this.arabic});

  final bool arabic;

  @override
  ConsumerState<_RadarTab> createState() => _RadarTabState();
}

class _RadarTabState extends ConsumerState<_RadarTab> {
  final _priceCtrl = TextEditingController();
  ApexWhatIfResult? _whatIf;
  bool _running = false;
  String? _error;

  @override
  void dispose() {
    _priceCtrl.dispose();
    super.dispose();
  }

  Future<void> _runWhatIf() async {
    final price = double.tryParse(_priceCtrl.text.trim().replaceAll(',', ''));
    if (price == null || price <= 0) {
      setState(() => _error = widget.arabic ? 'أدخل سعراً صحيحاً مثل 3580.50' : 'Enter a valid price like 3580.50');
      return;
    }
    setState(() {
      _running = true;
      _error = null;
    });
    try {
      final res = await ref.read(apexRepositoryProvider).whatIf(symbol: 'XAUUSD', hypotheticalClose: price);
      if (mounted) setState(() => _whatIf = res);
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    } finally {
      if (mounted) setState(() => _running = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final ar = widget.arabic;
    final gutter = AppSpacing.gutter(context);
    final radarAsync = ref.watch(apexRadarProvider);
    final c = context.colors;

    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
      children: [
        AppCard(
          highlight: true,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(ar ? 'محاكي ماذا لو؟ (What-If)' : 'What-If Close Simulator', style: context.textTheme.titleMedium),
              const SizedBox(height: AppSpacing.xxs),
              Text(
                ar
                    ? 'اختبر ماذا سيحدث لو أغلقت شمعة الذهب عند سعر معيّن:'
                    : 'Test which APEX pillars would trigger if XAUUSD closed at a price:',
                style: context.textTheme.bodySmall,
              ),
              const SizedBox(height: AppSpacing.sm),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _priceCtrl,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      decoration: InputDecoration(
                        hintText: ar ? 'مثال: 3580.50' : 'e.g. 3580.50',
                        labelText: ar ? 'سعر الإغلاق الافتراضي' : 'Hypothetical Close',
                      ),
                    ),
                  ),
                  const SizedBox(width: AppSpacing.sm),
                  AppButton(
                    label: ar ? 'فحص' : 'Check',
                    loading: _running,
                    compact: true,
                    onPressed: _runWhatIf,
                  ),
                ],
              ),
              if (_error != null) ...[
                const SizedBox(height: AppSpacing.xs),
                Text(_error!, style: context.textTheme.bodySmall!.copyWith(color: c.danger)),
              ],
              if (_whatIf case final res?) ...[
                const SizedBox(height: AppSpacing.sm),
                Text(res.summary(arabic: ar), style: context.textTheme.bodyMedium),
                const SizedBox(height: AppSpacing.xs),
                for (final sc in res.scenarios.take(5))
                  Padding(
                    padding: const EdgeInsets.only(top: AppSpacing.xxs),
                    child: Text(
                      '• ${sc.pillar} (${sc.direction.toUpperCase()}): ${sc.wouldTrigger ? (ar ? 'يتفعّل ✅' : 'Triggers ✅') : (ar ? 'قريب' : 'Near')} — ${sc.note(arabic: ar)}',
                      style: context.type.numSmall,
                    ),
                  ),
              ],
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.md),
        Text(ar ? 'رادار الفرص القريبة (Near-Miss)' : 'Near-Miss Radar', style: context.textTheme.titleMedium),
        const SizedBox(height: AppSpacing.xs),
        radarAsync.when(
          loading: () => const Center(child: CircularProgressIndicator()),
          error: (e, _) => AppCard(
            child: Text(
              ar
                  ? 'رادار الفرص القريبة غير متاح حالياً (قد يتطلب اشتراكاً فعالاً أو نبضة حديثة من VPS).'
                  : 'Near-Miss Radar is currently unavailable (may require active subscription or fresh VPS snapshot).',
              style: context.textTheme.bodySmall,
            ),
          ),
          data: (radar) {
            if (radar.nearMisses.isEmpty) {
              return AppCard(
                child: Text(
                  ar
                      ? 'آخر سعر مرصود ${radar.closePrice.toStringAsFixed(2)} — لا توجد فرص قريبة من العتبة حالياً.'
                      : 'Latest spot ${radar.closePrice.toStringAsFixed(2)} — no near-miss candidates right now.',
                  style: context.textTheme.bodyMedium,
                ),
              );
            }
            return Column(
              children: [
                for (final cand in radar.nearMisses) ...[
                  AppCard(
                    child: Row(
                      children: [
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text('${cand.pillar} · ${cand.direction.toUpperCase()}', style: context.textTheme.titleSmall),
                              Text(cand.condition(arabic: ar), style: context.textTheme.bodySmall),
                            ],
                          ),
                        ),
                        if (cand.distanceUsd != null)
                          Text(
                            '\$${cand.distanceUsd!.toStringAsFixed(2)}',
                            style: context.type.num.copyWith(color: c.accent),
                          ),
                      ],
                    ),
                  ),
                  const SizedBox(height: AppSpacing.xs),
                ],
              ],
            );
          },
        ),
      ],
    );
  }
}

class _DnaAndBuilderTab extends ConsumerStatefulWidget {
  const _DnaAndBuilderTab({required this.arabic});

  final bool arabic;

  @override
  ConsumerState<_DnaAndBuilderTab> createState() => _DnaAndBuilderTabState();
}

class _DnaAndBuilderTabState extends ConsumerState<_DnaAndBuilderTab> {
  final _balanceCtrl = TextEditingController(text: '10000');
  final _riskCtrl = TextEditingController(text: '0.50');
  final _dailyCtrl = TextEditingController(text: '3.0');
  final _strategyPromptCtrl = TextEditingController();
  final _strategyNameCtrl = TextEditingController();

  String _style = 'intraday_balanced';
  String _tpPreference = 'balanced';
  String _riskTolerance = 'medium';
  String _notifyMode = 'all';
  bool _hydrated = false;
  bool _savingDna = false;
  bool _buildingStrategy = false;
  ApexRiskPreview? _preview;
  StrategyFromTextResult? _builtStrategy;
  String? _statusMsg;

  @override
  void dispose() {
    _balanceCtrl.dispose();
    _riskCtrl.dispose();
    _dailyCtrl.dispose();
    _strategyPromptCtrl.dispose();
    _strategyNameCtrl.dispose();
    super.dispose();
  }

  void _hydrate(ApexTraderProfile p) {
    if (_hydrated) return;
    _hydrated = true;
    _balanceCtrl.text = p.accountSize.toStringAsFixed(0);
    _riskCtrl.text = p.riskPct.toStringAsFixed(2);
    _dailyCtrl.text = p.dailyLossLimitPct.toStringAsFixed(2);
    _style = p.style;
    _tpPreference = p.tpPreference;
    _riskTolerance = p.riskTolerance;
    _notifyMode = p.notifyMode;
  }

  Future<void> _saveProfile() async {
    setState(() {
      _savingDna = true;
      _statusMsg = null;
    });
    try {
      final balance = double.tryParse(_balanceCtrl.text.trim()) ?? 10000;
      final riskPct = (double.tryParse(_riskCtrl.text.trim()) ?? 0.50).clamp(0.10, 5.0);
      final dailyLoss = (double.tryParse(_dailyCtrl.text.trim()) ?? 3.0).clamp(0.50, 20.0);
      final profile = ApexTraderProfile(
        style: _style,
        tpPreference: _tpPreference,
        riskTolerance: _riskTolerance,
        riskPct: riskPct,
        dailyLossLimitPct: dailyLoss,
        maxNetDirRiskPct: 4.5,
        maxSlPctAccept: 1.60,
        notifyMode: _notifyMode,
        notifyOpenUpdates: true,
        minFitScore: 65,
        preferredPillars: const [],
        onboardingCompleted: true,
        accountSize: balance,
        leverage: 100,
        isMicroAccount: balance < 5000,
        microGraduationPct: 0,
      );
      await ref.read(apexRepositoryProvider).updateTraderProfile(profile);
      final preview = await ref.read(apexRepositoryProvider).riskPreview(
            symbol: 'XAUUSD',
            direction: 'buy',
            entryPrice: 3580.0,
            slPrice: 3550.0,
            accountSize: balance,
            riskPct: riskPct,
          );
      ref.invalidate(apexTraderProfileProvider);
      ref.invalidate(apexOpenSetupsProvider);
      if (mounted) {
        setState(() {
          _preview = preview;
          _statusMsg = widget.arabic
              ? 'تم حفظ ملف المتداول وتحديث حسابات اللوت ✅'
              : 'Trader DNA saved & lot sizing updated';
        });
      }
    } catch (e) {
      if (mounted) setState(() => _statusMsg = '$e');
    } finally {
      if (mounted) setState(() => _savingDna = false);
    }
  }

  Future<void> _compileStrategy({required bool save}) async {
    final prompt = _strategyPromptCtrl.text.trim();
    if (prompt.length < 5) return;
    setState(() => _buildingStrategy = true);
    try {
      final res = await ref.read(apexRepositoryProvider).buildStrategyFromText(
            prompt: prompt,
            name: _strategyNameCtrl.text.trim(),
            save: save,
          );
      if (mounted) setState(() => _builtStrategy = res);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text('$e')));
      }
    } finally {
      if (mounted) setState(() => _buildingStrategy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final ar = widget.arabic;
    final gutter = AppSpacing.gutter(context);
    final profileAsync = ref.watch(apexTraderProfileProvider);
    if (profileAsync.valueOrNull case final loaded?) _hydrate(loaded);

    return ListView(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
      children: [
        AppCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(ar ? 'هوية المتداول (Trader DNA)' : 'Trader DNA & Risk Engine', style: context.textTheme.titleMedium),
              const SizedBox(height: AppSpacing.xs),
              TextField(
                controller: _balanceCtrl,
                keyboardType: const TextInputType.numberWithOptions(decimal: true),
                decoration: InputDecoration(
                  labelText: ar ? 'رصيد الحساب (\$ — تلقائياً Auto-Grad تحت \$5K)' : 'Account Balance (\$ — Auto-Grad < \$5K)',
                ),
              ),
              const SizedBox(height: AppSpacing.xs),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _riskCtrl,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      decoration: InputDecoration(labelText: ar ? 'مخاطرة الصفقة (%)' : 'Risk / Trade (%)'),
                    ),
                  ),
                  const SizedBox(width: AppSpacing.sm),
                  Expanded(
                    child: TextField(
                      controller: _dailyCtrl,
                      keyboardType: const TextInputType.numberWithOptions(decimal: true),
                      decoration: InputDecoration(labelText: ar ? 'حد الخسارة اليومي (%)' : 'Max Daily Loss (%)'),
                    ),
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.sm),
              Text(ar ? 'أسلوب التداول:' : 'Trading Style:', style: context.textTheme.labelMedium),
              Wrap(
                spacing: AppSpacing.xs,
                children: [
                  for (final item in [
                    ('scalp', ar ? 'سكالبينغ' : 'Scalp'),
                    ('intraday_balanced', ar ? 'يومي متوازن' : 'Intraday Balanced'),
                    ('selective_trend', ar ? 'اتجاهي انتقائي' : 'Selective Trend'),
                  ])
                    ChoiceChip(
                      label: Text(item.$2),
                      selected: _style == item.$1,
                      showCheckmark: false,
                      onSelected: (_) => setState(() => _style = item.$1),
                    ),
                ],
              ),
              const SizedBox(height: AppSpacing.xs),
              Text(ar ? 'خيار الهدف الافتراضي (Multi-TP):' : 'Default Multi-TP:', style: context.textTheme.labelMedium),
              Wrap(
                spacing: AppSpacing.xs,
                children: [
                  for (final item in [
                    ('conservative', ar ? 'محافظ' : 'Conservative'),
                    ('balanced', ar ? 'متوازن (موصى به)' : 'Balanced'),
                    ('runner', ar ? 'ممتد (Runner)' : 'Runner'),
                  ])
                    ChoiceChip(
                      label: Text(item.$2),
                      selected: _tpPreference == item.$1,
                      showCheckmark: false,
                      onSelected: (_) => setState(() => _tpPreference = item.$1),
                    ),
                ],
              ),
              const SizedBox(height: AppSpacing.xs),
              Text(ar ? 'تحمّل المخاطرة:' : 'Risk Tolerance:', style: context.textTheme.labelMedium),
              Wrap(
                spacing: AppSpacing.xs,
                children: [
                  for (final item in [
                    ('low', ar ? 'منخفض' : 'Low'),
                    ('medium', ar ? 'متوسط' : 'Medium'),
                    ('high', ar ? 'مرتفع' : 'High'),
                  ])
                    ChoiceChip(
                      label: Text(item.$2),
                      selected: _riskTolerance == item.$1,
                      showCheckmark: false,
                      onSelected: (_) => setState(() => _riskTolerance = item.$1),
                    ),
                ],
              ),
              const SizedBox(height: AppSpacing.xs),
              Text(ar ? 'فلتر تيليغرام الشخصي:' : 'Personal Telegram Filter:', style: context.textTheme.labelMedium),
              Wrap(
                spacing: AppSpacing.xs,
                children: [
                  ChoiceChip(
                    label: Text(ar ? 'كل الفرص' : 'All Signals'),
                    selected: _notifyMode == 'all',
                    showCheckmark: false,
                    onSelected: (_) => setState(() => _notifyMode = 'all'),
                  ),
                  ChoiceChip(
                    label: Text(ar ? 'المناسبة فقط (Fit ≥ 65)' : 'Matched Only (Fit ≥ 65)'),
                    selected: _notifyMode == 'matched_only',
                    showCheckmark: false,
                    onSelected: (_) => setState(() => _notifyMode = 'matched_only'),
                  ),
                ],
              ),
              const SizedBox(height: AppSpacing.sm),
              AppButton(
                label: ar ? 'حفظ ومعاينة اللوت' : 'Save & Preview Lot Size',
                loading: _savingDna,
                expand: true,
                onPressed: _saveProfile,
              ),
              if (_statusMsg != null) ...[
                const SizedBox(height: AppSpacing.xs),
                Text(_statusMsg!, style: context.textTheme.bodySmall!.copyWith(color: context.colors.up)),
              ],
              if (_preview case final prev?) ...[
                const SizedBox(height: AppSpacing.sm),
                Text(
                  ar
                      ? 'معاينة على ستوب \$30: اللوت ${prev.personalPlan.recommendedLots.toStringAsFixed(2)} · المخاطرة \$${prev.personalPlan.effectiveRiskUsd.toStringAsFixed(2)} · Fit ${prev.personalPlan.fitScore}/100'
                      : 'Preview (\$30 SL): Lot ${prev.personalPlan.recommendedLots.toStringAsFixed(2)} · Risk \$${prev.personalPlan.effectiveRiskUsd.toStringAsFixed(2)} · Fit ${prev.personalPlan.fitScore}/100',
                  style: context.type.numSmall.copyWith(color: context.colors.accent),
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.md),
        AppCard(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(ar ? 'باني الاستراتيجيات بالذكاء الاصطناعي' : 'AI Strategy Builder (From Text)', style: context.textTheme.titleMedium),
              const SizedBox(height: AppSpacing.xxs),
              Text(
                ar
                    ? 'اكتب فكرتك بالعربي أو الإنجليزي (مثل: اشترِ عند تقاطع EMA 20 فوق EMA 50 مع RSI أقل من 65) ليحوّلها النظام لاستراتيجية جاهزة للباكتيست.'
                    : 'Describe your trading rule in Arabic or English to compile a validated custom strategy ready for backtesting.',
                style: context.textTheme.bodySmall,
              ),
              const SizedBox(height: AppSpacing.sm),
              TextField(
                controller: _strategyNameCtrl,
                decoration: InputDecoration(labelText: ar ? 'اسم الاستراتيجية (اختياري)' : 'Strategy Name (optional)'),
              ),
              const SizedBox(height: AppSpacing.xs),
              TextField(
                controller: _strategyPromptCtrl,
                minLines: 2,
                maxLines: 4,
                decoration: InputDecoration(
                  labelText: ar ? 'وصف الاستراتيجية' : 'Strategy Rules Description',
                  hintText: ar ? 'مثال: شراء عند RSI تحت 30 وبيع فوق 70' : 'e.g. Buy when RSI crosses below 30, sell above 70',
                ),
              ),
              const SizedBox(height: AppSpacing.sm),
              Row(
                children: [
                  Expanded(
                    child: AppButton.secondary(
                      label: ar ? 'معاينة فقط' : 'Preview',
                      loading: _buildingStrategy,
                      compact: true,
                      onPressed: () => _compileStrategy(save: false),
                    ),
                  ),
                  const SizedBox(width: AppSpacing.sm),
                  Expanded(
                    child: AppButton(
                      label: ar ? 'بناء وحفظ' : 'Build & Save',
                      loading: _buildingStrategy,
                      compact: true,
                      onPressed: () => _compileStrategy(save: true),
                    ),
                  ),
                ],
              ),
              if (_builtStrategy case final built?) ...[
                const SizedBox(height: AppSpacing.sm),
                Text(built.name, style: context.textTheme.titleSmall),
                Text(built.explanation(arabic: ar), style: context.textTheme.bodySmall),
                if (built.savedStrategyId != null)
                  Padding(
                    padding: const EdgeInsets.only(top: AppSpacing.xxs),
                    child: Text(
                      ar ? 'تم الحفظ في استراتيجياتي بنجاح ✅' : 'Saved to My Strategies',
                      style: context.textTheme.labelMedium!.copyWith(color: context.colors.up),
                    ),
                  ),
              ],
            ],
          ),
        ),
      ],
    );
  }
}

class _PriceStat extends StatelessWidget {
  const _PriceStat({required this.label, required this.value, this.color});

  final String label;
  final String value;
  final Color? color;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: context.textTheme.labelSmall),
        Text(value, style: context.type.num.copyWith(color: color ?? context.colors.fg)),
      ],
    );
  }
}

class _TagChip extends StatelessWidget {
  const _TagChip({required this.label, required this.color, required this.bg});

  final String label;
  final Color color;
  final Color bg;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs),
      decoration: BoxDecoration(color: bg, borderRadius: AppRadii.badge),
      child: Text(label, style: context.textTheme.labelSmall!.copyWith(color: color)),
    );
  }
}
