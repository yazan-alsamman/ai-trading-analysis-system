import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../markets/data/market_providers.dart';
import '../../markets/data/market_status.dart';
import '../../markets/models/market_models.dart';
import '../../markets/view_models/market_view_model.dart';
import '../../markets/widgets/price_chart.dart';
import '../../strategy_signals/widgets/live_activation_section.dart';
import '../data/strategy_lab_repository.dart';
import '../models/backtest_compare.dart';
import '../models/custom_strategy_models.dart';
import '../models/strategy_lab_models.dart';
import '../view_models/custom_strategies_providers.dart';
import '../view_models/strategy_lab_providers.dart';
import '../widgets/custom_strategy_text.dart';
import '../widgets/my_strategies_section.dart';
import '../widgets/strategy_lab_text.dart';
import '../widgets/strategy_lab_widgets.dart';

/// R7c: مختبر الاستراتيجيات. الخادم بيقرّر (الإشارة والاختبار والنتائج)،
/// والشاشة بتختار وبتعرض بس: الاستراتيجية، إعداداتها (متحقّق منها بحدود
/// الخادم)، الإطار، الإشارة الحالية + رسم صغير بعلاماتها، الفترة + "Run
/// backtest"، التقدّم، النتيجة، والاختبارات السابقة. NotAdviceNotice آخر شي.
class StrategyLabScreen extends ConsumerStatefulWidget {
  const StrategyLabScreen({super.key});

  @override
  ConsumerState<StrategyLabScreen> createState() => _StrategyLabScreenState();
}

class _StrategyLabScreenState extends ConsumerState<StrategyLabScreen> {
  final Map<String, TextEditingController> _controllers = {};

  /// R7d: "Use in lab" من استراتيجياتي = رجوع لفوق (الإشارة + Run)
  final ScrollController _scroll = ScrollController();
  String? _controllersFor;
  Map<String, ParamErrorKind> _errors = const {};
  bool _starting = false;
  bool _cancelling = false;
  Object? _runError;

  /// آخر حالة ظاهرة للاختبار الشغّال (لما الشاشة مخفية / عم تعيد التحميل)
  ({String id, BacktestRun run})? _lastRun;

  /// MOBILE-14: وضع المقارنة (مربعات اختيار) والمختار بترتيبه
  bool _comparing = false;
  Set<String> _picked = const {};

  void _setComparing(bool on) => setState(() {
        _comparing = on;
        _picked = const {};
      });

  /// آخر شموع الرسم الصغير
  ({(String, Timeframe) key, List<Candle> candles})? _lastCandles;

  @override
  void dispose() {
    _scroll.dispose();
    for (final c in _controllers.values) {
      c.dispose();
    }
    super.dispose();
  }

  void _syncControllers(SelectedStrategy sel) {
    if (_controllersFor == sel.strategy.key) return;
    for (final c in _controllers.values) {
      c.dispose();
    }
    _controllers
      ..clear()
      ..addAll({
        for (final p in sel.strategy.params)
          p.name: TextEditingController(text: p.format(sel.values[p.name] ?? p.defaultValue)),
      });
    _controllersFor = sel.strategy.key;
    _errors = const {};
  }

  void _onParamChanged(SelectedStrategy sel) {
    final raw = {for (final e in _controllers.entries) e.key: e.value.text};
    final errors = validateStrategyParams(sel.strategy, raw);
    setState(() => _errors = errors);
    if (errors.isNotEmpty) return;
    ref.read(strategyLabSettingsProvider.notifier).setParams({
      for (final p in sel.strategy.params) p.name: parseParamInput(raw[p.name]!)!,
    });
  }

  void _resetParams(SelectedStrategy sel) {
    for (final p in sel.strategy.params) {
      _controllers[p.name]?.text = p.format(p.defaultValue);
    }
    setState(() => _errors = const {});
    ref.read(strategyLabSettingsProvider.notifier).resetParams();
  }

  Future<void> _pickStrategy(StrategyCatalog catalog, SelectedStrategy sel) async {
    final mine = ref.read(myStrategiesProvider).valueOrNull ?? const <CustomStrategySummary>[];
    final key = await showModalBottomSheet<String>(
      context: context,
      useRootNavigator: true,
      showDragHandle: true,
      isScrollControlled: true,
      builder: (context) => _StrategySheet(catalog: catalog, mine: mine, selected: sel.strategy.key),
    );
    if (key == null || key == sel.strategy.key || !mounted) return;
    ref.read(strategyLabSettingsProvider.notifier).selectStrategy(key);
  }

  Future<void> _run(SelectedStrategy sel) async {
    final gold = ref.read(goldInstrumentProvider).valueOrNull;
    // R7c3: بلا اتصال = ولا طلب (الزر أصلًا معطّل)
    if (gold == null || _starting || !ref.read(labConnectionProvider).online) return;
    setState(() {
      _starting = true;
      _runError = null;
    });
    try {
      final request = BacktestRequest.forRange(
        instrumentId: gold.id,
        timeframe: sel.timeframe,
        strategyKey: sel.strategy.key,
        params: sel.requestParams,
        range: sel.range,
        now: ref.read(marketNowProvider)(),
      );
      final id = await ref.read(strategyLabRepositoryProvider).createBacktest(request);
      if (!mounted) return;
      ref.read(activeBacktestIdProvider.notifier).state = id;
      ref.invalidate(pastBacktestsProvider);
    } catch (error) {
      if (mounted) setState(() => _runError = error);
    } finally {
      if (mounted) setState(() => _starting = false);
    }
  }

  Future<void> _cancel(String id) async {
    final l10n = AppLocalizations.of(context)!;
    setState(() => _cancelling = true);
    try {
      await ref.read(backtestJobProvider(id).notifier).cancel();
    } catch (error) {
      if (mounted) {
        final now = ref.read(marketNowProvider)();
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(backtestErrorText(context, l10n, error, now))));
      }
    } finally {
      if (mounted) setState(() => _cancelling = false);
    }
  }

  /// R7d: استراتيجية من "استراتيجياتي" = المختارة + رجوع لفوق
  void _useCustom(CustomStrategySummary s) {
    ref.read(strategyLabSettingsProvider.notifier).selectStrategy(s.key);
    if (_scroll.hasClients) {
      if (context.reduceMotion) {
        _scroll.jumpTo(0);
      } else {
        _scroll.animateTo(0, duration: const Duration(milliseconds: 300), curve: Curves.easeOutCubic);
      }
    }
  }

  Future<void> _refresh() async {
    // R7c3: بلا اتصال = ولا طلب (وآخر قائمة اختبارات بتضل)؛ بيتحدّث لحالو لما يرجع
    if (!ref.read(labConnectionProvider).online) return;
    // R7d: استراتيجياتي كمان (القائمة بتضل إذا فشل)
    ref.read(myStrategiesProvider.notifier).refresh().ignore();
    if (ref.read(resolvedInstrumentsProvider).hasError) ref.invalidate(resolvedInstrumentsProvider);
    ref.invalidate(strategySignalProvider);
    ref.invalidate(pastBacktestsProvider);
    if (ref.read(strategyCatalogProvider).valueOrNull?.fromServer == false) ref.invalidate(strategyCatalogProvider);
  }

  /// R7c2: آخر حالة انتظار بالطابور (لما الشاشة مخفية)
  BacktestQueueWait _lastWait = BacktestQueueWait.none;

  /// الاختبار الشغّال: بس لما الشاشة ظاهرة بنتفرّج عليه (= السؤال شغّال)
  AsyncValue<BacktestRun>? _watchJob(bool visible) {
    final id = ref.watch(activeBacktestIdProvider);
    if (id == null) return null;
    final kept = _lastRun?.id == id ? _lastRun!.run : null;
    if (!visible) return kept == null ? null : AsyncData(kept);
    _lastWait = ref.watch(backtestQueueWaitProvider(id));
    final job = ref.watch(backtestJobProvider(id));
    if (job.valueOrNull case final run?) {
      _lastRun = (id: id, run: run);
      return job;
    }
    if (job.isLoading && kept != null) return AsyncData(kept);
    // R7c3: انقطع الاتصال والشاشة رجعت = آخر حالة بتضل (بيسأل لحالو لما يرجع)
    if (job.error case final ApiException e when e.isOffline && kept != null) return AsyncData(kept);
    return job;
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final gold = ref.watch(goldInstrumentProvider);
    final visible = TickerMode.valuesOf(context).enabled;

    final List<Widget> slivers;
    if (gold.isLoading && !gold.hasValue) {
      slivers = [_box(const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 4, radius: AppRadii.card)))];
    } else if (gold.hasError && !gold.hasValue) {
      slivers = [
        _box(ErrorState(message: l10n.labLoadError, onRetry: () => ref.invalidate(resolvedInstrumentsProvider))),
      ];
    } else if (gold.valueOrNull == null) {
      slivers = [
        _box(EmptyState(
          icon: Icons.science_outlined,
          title: l10n.watchlistEmpty,
          actionLabel: l10n.tryAgain,
          onAction: () => ref.invalidate(resolvedInstrumentsProvider),
        )),
      ];
    } else {
      slivers = _content(context, gold.value!, visible);
    }

    final online = ref.watch(labConnectionProvider.select((c) => c.online));
    return PopScope(
      // الرجوع بوضع المقارنة = طلوع من الوضع بس
      canPop: !_comparing,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop && _comparing) _setComparing(false);
      },
      child: Scaffold(
        bottomNavigationBar: _comparing
            ? _CompareBar(
                count: _picked.length,
                onCancel: () => _setComparing(false),
                onCompare:
                    online && canCompare(_picked.length) ? () => context.pushBacktestCompare(_picked.toList()) : null,
              )
            : null,
        body: SafeArea(
          bottom: false,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              PageHeader(title: l10n.labTitle, back: const PageBackButton(), icon: Icons.science_outlined),
              Expanded(
                child: RefreshIndicator(
                  onRefresh: _refresh,
                  color: context.colors.accent,
                  child: CustomScrollView(
                    controller: _scroll,
                    physics: const AlwaysScrollableScrollPhysics(),
                    slivers: [
                      SliverPadding(
                        padding: EdgeInsets.symmetric(horizontal: gutter),
                        sliver: SliverMainAxisGroup(slivers: slivers),
                      ),
                      SliverPadding(
                        padding: EdgeInsets.fromLTRB(gutter, AppSpacing.lg, gutter, AppSpacing.xxl),
                        sliver: const SliverToBoxAdapter(child: NotAdviceNotice()),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  static Widget _box(Widget child, {double top = AppSpacing.md}) =>
      SliverToBoxAdapter(child: Padding(padding: EdgeInsets.only(top: top), child: child));

  List<Widget> _content(BuildContext context, ResolvedInstrument gold, bool visible) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final catalog = ref.watch(strategyCatalogProvider).valueOrNull;
    final selected = ref.watch(selectedStrategyProvider).valueOrNull;
    if (catalog == null || selected == null) {
      return [_box(const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 4, radius: AppRadii.card)))];
    }
    _syncControllers(selected);
    final strategy = selected.strategy;
    final custom = selected.custom;
    final eyebrow = custom != null ? l10n.myStrategyLabel : strategyCategory(l10n, strategy);
    final description = custom != null ? '' : strategyDescription(l10n, strategy);
    final paramsOk = _errors.isEmpty;
    final job = _watchJob(visible);
    final wait = job == null ? BacktestQueueWait.none : _lastWait;
    // R7c2: وقفنا نسأل بعد 5 د بالطابور = Run بيرجع متاح (الخادم بيقول 429 إذا في 2)
    final running = (job?.valueOrNull?.status.isActive ?? false) && wait != BacktestQueueWait.gaveUp;
    final signal = paramsOk ? ref.watch(strategySignalProvider(selected.signalQuery)) : null;
    // R7c3: بلا اتصال = ولا طلب جديد، والإشارة القديمة ما بتنعرض
    final offline = ref.watch(labConnectionProvider.select((c) => !c.online));
    // R7c2: الـ preview فشل / مش متاح = قسم الإشارة الحالية مخفي كلو (ولا رسالة خطأ)؛
    // R7c3: وبلا اتصال كمان (فورًا)؛ بيرجع لحالو لما يوصل الجواب بعد رجوع الاتصال
    final signalHidden = paramsOk && (offline || (signal != null && signal.hasError && !signal.isLoading));
    final quota = ref.watch(pastBacktestsProvider).valueOrNull?.quota;
    final now = ref.read(marketNowProvider)();

    return [
      _box(
        Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const RuleBasedTag(),
            const SizedBox(height: AppSpacing.xs),
            Text(l10n.labIntro, style: context.textTheme.bodyMedium),
          ],
        ),
        top: 0,
      ),
      // ── الاستراتيجية ──
      _box(LabSectionTitle(l10n.labStrategy), top: AppSpacing.lg),
      _box(
        AppCard(
          onTap: () => _pickStrategy(catalog, selected),
          semanticLabel: [
            '${l10n.labStrategy}: ${strategyDisplayName(l10n, strategy, selected.values)}',
            if (eyebrow.isNotEmpty) eyebrow,
            if (description.isNotEmpty) description,
            l10n.labChangeStrategy,
          ].join('. '),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (eyebrow.isNotEmpty) Text(eyebrow, style: context.textTheme.labelSmall!.copyWith(color: c.fg2)),
                    Text(strategyDisplayName(l10n, strategy, selected.values), style: context.textTheme.titleSmall),
                    if (description.isNotEmpty) ...[
                      const SizedBox(height: AppSpacing.xxs),
                      Text(description, style: context.textTheme.bodySmall),
                    ],
                  ],
                ),
              ),
              ExcludeSemantics(child: Icon(Icons.unfold_more_rounded, size: AppSizes.iconMd, color: c.fg3)),
            ],
          ),
        ),
        top: 0,
      ),
      // ── الإعدادات ──
      if (strategy.params.isNotEmpty) ...[
        _box(LabSectionTitle(l10n.labParameters), top: AppSpacing.lg),
        _box(
          AppCard(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                for (final p in strategy.params) _paramField(context, selected, p),
                Align(
                  alignment: AlignmentDirectional.centerStart,
                  child: AppButton.ghost(
                      label: l10n.labResetDefaults, compact: true, onPressed: () => _resetParams(selected)),
                ),
              ],
            ),
          ),
          top: 0,
        ),
      ],
      // ── R7d: قواعد استراتيجية المستخدم (بدل الإعدادات) ──
      if (custom != null) ...[
        _box(LabSectionTitle(l10n.labStrategyRules), top: AppSpacing.lg),
        _box(_CustomRulesCard(strategy: custom), top: 0),
      ],
      // ── الإطار ──
      _box(LabSectionTitle(l10n.timeframe), top: AppSpacing.lg),
      _box(
        LabChipRow(
          label: l10n.timeframe,
          children: [
            for (final tf in kLabTimeframes)
              ChoiceChip(
                label: Text(tf.label, style: context.type.numSmall),
                selected: selected.timeframe == tf,
                showCheckmark: false,
                materialTapTargetSize: MaterialTapTargetSize.padded,
                onSelected: (_) {
                  final adjusted = ref.read(strategyLabSettingsProvider.notifier).setTimeframe(tf);
                  // Y2: سنة على 1m → 6 شهور، ومنقول
                  if (adjusted) {
                    ScaffoldMessenger.of(context)
                      ..hideCurrentSnackBar()
                      ..showSnackBar(SnackBar(
                        content: Text(l10n.labRangeSwitched(
                          rangeLabel(l10n, BacktestRange.y1),
                          rangeLabel(l10n, BacktestRange.m6),
                        )),
                      ));
                  }
                },
              ),
          ],
        ),
        top: 0,
      ),
      // ── الإشارة الحالية ──
      if (!signalHidden) ...[
        _box(LabSectionTitle(l10n.labCurrentSignal), top: AppSpacing.lg),
        _box(
          AppCard(
            child: paramsOk
                ? StrategySignalSummary(query: selected.signalQuery, symbol: gold.symbol)
                : Text(l10n.labFixParams, style: context.textTheme.bodyMedium),
          ),
          top: 0,
        ),
        if (paramsOk) _signalChart(context, gold, selected, visible),
      ],
      // ── MOBILE-07: الإشارات الحية (تفعيل الإعداد المعروض على الذهب) ──
      _box(LabSectionTitle(l10n.ssLiveTitle), top: AppSpacing.lg),
      _box(
        LiveActivationSection(
          strategyKey: strategy.key,
          strategyName: custom?.name ?? strategyDisplayName(l10n, strategy, selected.values),
          instrumentId: gold.id,
          timeframe: selected.timeframe,
          params: selected.requestParams,
          enabled: paramsOk,
        ),
        top: 0,
      ),
      // ── الاختبار ──
      _box(LabSectionTitle(l10n.labBacktest), top: AppSpacing.lg),
      _box(
        Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            // R7c2: صف واحد (بيتمرّر أفقيًا إذا ما وسع، "1 year" ولا مرة لحالو بسطر)
            LabChipRow(
              label: l10n.labRange,
              children: [
                for (final r in BacktestRange.values)
                  ChoiceChip(
                    label: Text(rangeLabel(l10n, r)),
                    selected: selected.range == r,
                    showCheckmark: false,
                    materialTapTargetSize: MaterialTapTargetSize.padded,
                    // Y2: سنة مش متاحة على شموع الدقيقة (معطّلة + السبب تحت)
                    onSelected: r.availableOn(selected.timeframe)
                        ? (_) => ref.read(strategyLabSettingsProvider.notifier).setRange(r)
                        : null,
                  ),
              ],
            ),
            if (!BacktestRange.y1.availableOn(selected.timeframe)) ...[
              const SizedBox(height: AppSpacing.xxs),
              Text(labYearNotOn1mText(l10n), style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
            ],
            // Y2: من وين بتبلّش بيانات الذهب (تاريخ الجهاز، EN + AR)
            const SizedBox(height: AppSpacing.xxs),
            Text(
              l10n.labGoldDataStarts(labDate(context, kGoldDataStartLocalDay)),
              style: context.textTheme.bodySmall!.copyWith(color: c.fg2),
            ),
            const SizedBox(height: AppSpacing.sm),
            AppButton(
              label: l10n.labRun,
              icon: Icons.play_arrow_rounded,
              expand: true,
              loading: _starting,
              onPressed: paramsOk && !running && !_starting && !offline ? () => _run(selected) : null,
            ),
            if (offline) ...[
              const SizedBox(height: AppSpacing.xs),
              Text(l10n.labOffline, style: context.textTheme.bodySmall),
            ],
            if (quota != null) ...[
              const SizedBox(height: AppSpacing.xs),
              Text(l10n.labQuota('${quota.remaining}', '${quota.limit}'), style: context.textTheme.bodySmall),
            ],
            if (_runError case final error?) ...[
              const SizedBox(height: AppSpacing.xs),
              Semantics(
                liveRegion: true,
                child: Text(
                  backtestErrorText(context, l10n, error, now),
                  style: context.textTheme.bodyMedium!.copyWith(color: c.danger),
                ),
              ),
            ],
            const SizedBox(height: AppSpacing.xs),
            if (job?.valueOrNull?.status != BacktestStatus.completed) const BacktestRulesCaption(),
          ],
        ),
        top: 0,
      ),
      ...?switch (job) {
        null => null,
        AsyncData(value: final run) => backtestResultSlivers(
            context,
            ref,
            run: run,
            precision: gold.precision,
            cancelling: _cancelling,
            onCancel: () => _cancel(run.id),
            wait: wait,
            onKeepWaiting: () => ref.read(backtestQueueWaitProvider(run.id).notifier).keepWaiting(),
          ),
        AsyncError(:final error) => [
            _box(ErrorState(
              message: backtestErrorText(context, l10n, error, now),
              onRetry: () => ref.invalidate(backtestJobProvider(ref.read(activeBacktestIdProvider)!)),
            )),
          ],
        _ => [_box(const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card)))],
      },
      // ── الاختبارات السابقة ──
      ..._past(context),
      // ── R7d: استراتيجياتي ──
      _box(MyStrategiesSection(onUse: _useCustom), top: AppSpacing.lg),
    ];
  }

  Widget _paramField(BuildContext context, SelectedStrategy sel, StrategyParamSpec p) {
    final l10n = AppLocalizations.of(context)!;
    final label = paramLabel(l10n, sel.strategy.key, p);
    final controller = _controllers[p.name]!;
    final kind = p.kind;
    if (kind == StrategyParamKind.toggle) {
      // R7c2: مفتاح + شرح سطر واحد (القارئ الصوتي بيقرا العنوان + الشرح)
      final help = paramToggleHelp(l10n, sel.strategy.key, p);
      return SwitchListTile(
        contentPadding: EdgeInsets.zero,
        title: Text(label),
        subtitle: help == null ? null : Text(help),
        value: parseParamInput(controller.text) == 1,
        onChanged: (on) {
          controller.text = on ? '1' : '0';
          _onParamChanged(sel);
        },
      );
    }
    final error = _errors[p.name];
    final zeroOff = kind == StrategyParamKind.zeroOff;
    final range = l10n.labParamRange(p.format(p.min), p.format(p.max));
    return Padding(
      padding: const EdgeInsets.only(bottom: AppSpacing.sm),
      child: TextField(
        controller: controller,
        keyboardType: TextInputType.numberWithOptions(decimal: !p.isInteger),
        inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9٠-٩.,٫]'))],
        textInputAction: TextInputAction.next,
        decoration: InputDecoration(
          labelText: label,
          // R7c2: "0 = off" بعنوان الخادم = سطر "0 بيوقّف هالفلتر" + "Off" جنب الحقل لما يكون 0
          helperText: error == null ? (zeroOff ? '$range\n${l10n.labParamZeroOff}' : range) : null,
          suffixText: zeroOff && error == null && parseParamInput(controller.text) == 0 ? l10n.labParamOff : null,
          errorText: error == null ? null : paramErrorText(l10n, p, error),
          errorMaxLines: 3,
          helperMaxLines: 4,
        ),
        onChanged: (_) => _onParamChanged(sel),
      ),
    );
  }

  /// رسم صغير بعلامات الإشارات من الخادم (بس إذا الخادم بعت علامات)
  Widget _signalChart(BuildContext context, ResolvedInstrument gold, SelectedStrategy sel, bool visible) {
    final l10n = AppLocalizations.of(context)!;
    final markers = ref.watch(strategySignalProvider(sel.signalQuery)).valueOrNull?.markers ?? const [];
    if (markers.isEmpty) return const SliverToBoxAdapter(child: SizedBox.shrink());
    final key = (gold.symbol, sel.timeframe);
    final kept = _lastCandles?.key == key ? _lastCandles!.candles : null;
    List<Candle>? candles = kept;
    if (visible) {
      final live = ref.watch(liveCandlesProvider(key));
      if (live.valueOrNull case final list?) {
        _lastCandles = (key: key, candles: list);
        candles = list;
      }
    }
    if (candles == null || candles.isEmpty) return const SliverToBoxAdapter(child: SizedBox.shrink());
    return _box(
      Semantics(
        label: l10n.labMarkersSpoken('${markers.length}'),
        child: AppCard(
          padding: const EdgeInsets.all(AppSpacing.xs),
          child: PriceChart(
            candles: candles,
            instrument: gold.toInstrument(),
            timeframe: sel.timeframe,
            chartType: ChartType.candles,
            indicators: const {},
            height: PriceChart.compactHeight,
            animated: false,
            markers: [for (final m in markers) ChartMarker(time: m.time, buy: m.buy)],
          ),
        ),
      ),
      top: AppSpacing.sm,
    );
  }

  List<Widget> _past(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    // MOBILE-14: وضع المقارنة = قائمة أطول (حتى يوصل الاختيار لـ 6)
    final past = ref.watch(_comparing ? compareCandidatesProvider : pastBacktestsProvider);
    final online = ref.watch(labConnectionProvider.select((c) => c.online));
    final list = past.valueOrNull;
    final completed = list?.items.where(canPickForCompare).length ?? 0;
    final showCompare =
        !_comparing && online && list != null && (completed >= kCompareMin || list.total > list.items.length);
    final title = _box(
      Row(
        children: [
          Expanded(child: LabSectionTitle(l10n.labPastBacktests)),
          if (showCompare)
            AppButton.ghost(
              label: l10n.labCompare,
              icon: Icons.compare_arrows_rounded,
              compact: true,
              onPressed: () => _setComparing(true),
            ),
        ],
      ),
      top: AppSpacing.lg,
    );
    return past.when(
      skipLoadingOnRefresh: true,
      loading: () => [
        title,
        _box(const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card)), top: 0)
      ],
      error: (error, _) => [
        title,
        // R7c3: بلا اتصال = سطر هادي بلا زر (بتنحمّل لحالها لما يرجع الاتصال)
        if (error is ApiException && error.isOffline)
          _box(Text(l10n.labPastOffline, style: context.textTheme.bodyMedium), top: 0)
        else
          _box(
            Row(
              children: [
                Expanded(child: Text(l10n.labPastError, style: context.textTheme.bodyMedium)),
                AppButton.ghost(
                    label: l10n.tryAgain, compact: true, onPressed: () => ref.invalidate(pastBacktestsProvider)),
              ],
            ),
            top: 0,
          ),
      ],
      data: (list) => [
        title,
        if (_comparing) _box(Text(l10n.labCompareHint, style: context.textTheme.bodyMedium), top: 0),
        _box(
          list.items.isEmpty
              ? Text(l10n.labPastEmpty, style: context.textTheme.bodyMedium)
              : AppCard(
                  padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.xxs),
                  child: Column(
                    children: [
                      for (final run in list.items)
                        PastBacktestRow(
                          run: run,
                          selection: _comparing
                              ? (
                                  selected: _picked.contains(run.id),
                                  enabled: _picked.contains(run.id) ||
                                      (canPickForCompare(run) && _picked.length < kCompareMax),
                                  onToggle: () => setState(() => _picked = toggleCompare(_picked, run)),
                                )
                              : null,
                        ),
                    ],
                  ),
                ),
          top: _comparing ? AppSpacing.xs : 0,
        ),
      ],
    );
  }
}

/// اختبار سابق (صف واحد = زر واحد يفتح النتيجة)
class PastBacktestRow extends ConsumerWidget {
  const PastBacktestRow({super.key, required this.run, this.selection});

  final BacktestRun run;

  /// MOBILE-14: وضع المقارنة (null = صف عادي يفتح النتيجة)
  final ({bool selected, bool enabled, VoidCallback onToggle})? selection;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final title = runStrategyName(l10n, ref, run);
    final period = [
      if (run.timeframe case final tf?) tf.label,
      if ((run.start, run.end) case (final s?, final e?)) '${labDate(context, s)} – ${labDate(context, e)}',
    ].join(' · ');
    final ret = run.metrics?.totalReturnPct;
    final status = statusText(l10n, run);
    final trailing =
        UnitText.join([status, if (ret != null) '${l10n.labStatReturn} ${UnitText(l10n).signedPercent(ret)}']);
    if (selection case final pick?) return _selectable(context, l10n, title, period, trailing, pick);
    return Semantics(
      container: true,
      button: true,
      label: stripBidiIsolates([title, period, trailing].where((s) => s.isNotEmpty).join(', ')),
      hint: l10n.labOpensResult,
      onTap: () => context.pushBacktestResult(run.id),
      excludeSemantics: true,
      child: InkWell(
        onTap: () => context.pushBacktestResult(run.id),
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: AppSizes.minTap),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: AppSpacing.xs),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(title, style: context.textTheme.titleSmall),
                      if (period.isNotEmpty) Text(period, style: context.textTheme.bodySmall),
                      Text(trailing, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
                    ],
                  ),
                ),
                Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

extension on PastBacktestRow {
  /// صف بمربع اختيار: الضغطة بتختار (مش بتفتح). غير المكتمل معطّل مع السبب.
  Widget _selectable(
    BuildContext context,
    AppLocalizations l10n,
    String title,
    String period,
    String trailing,
    ({bool selected, bool enabled, VoidCallback onToggle}) pick,
  ) {
    final c = context.colors;
    final completed = canPickForCompare(run);
    final onTap = pick.enabled ? pick.onToggle : null;
    final muted = !pick.enabled;
    return Semantics(
      container: true,
      checked: pick.selected,
      enabled: pick.enabled,
      label: stripBidiIsolates([
        title,
        period,
        trailing,
        if (!completed) l10n.labCompareOnlyCompleted,
      ].where((s) => s.isNotEmpty).join(', ')),
      onTap: onTap,
      excludeSemantics: true,
      child: InkWell(
        onTap: onTap,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: AppSizes.minTap),
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: AppSpacing.xs),
            child: Row(
              children: [
                Checkbox(value: pick.selected, onChanged: onTap == null ? null : (_) => onTap()),
                const SizedBox(width: AppSpacing.xs),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(title, style: context.textTheme.titleSmall!.copyWith(color: muted ? c.fgDisabled : null)),
                      if (period.isNotEmpty)
                        Text(period, style: context.textTheme.bodySmall!.copyWith(color: muted ? c.fgDisabled : null)),
                      Text(trailing, style: context.textTheme.bodySmall!.copyWith(color: muted ? c.fgDisabled : c.fg2)),
                      if (!completed)
                        Text(l10n.labCompareOnlyCompleted, style: context.textTheme.bodySmall!.copyWith(color: c.fg3)),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// MOBILE-14: شريط وضع المقارنة: «تم اختيار N من 6» + «إلغاء» + «قارن» (2–6)
class _CompareBar extends StatelessWidget {
  const _CompareBar({required this.count, required this.onCancel, required this.onCompare});

  final int count;
  final VoidCallback onCancel;
  final VoidCallback? onCompare;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);
    return DecoratedBox(
      decoration: BoxDecoration(
        color: c.sheet,
        border: Border(top: BorderSide(color: c.hairline, width: AppSizes.hairline)),
      ),
      child: SafeArea(
        top: false,
        child: Padding(
          padding: EdgeInsets.symmetric(horizontal: gutter, vertical: AppSpacing.sm),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Semantics(
                liveRegion: true,
                child: Text(
                  l10n.labCompareSelected('$count', '$kCompareMax'),
                  style: context.textTheme.bodyMedium,
                ),
              ),
              const SizedBox(height: AppSpacing.xs),
              Row(
                children: [
                  Expanded(child: AppButton.secondary(label: l10n.cancel, expand: true, onPressed: onCancel)),
                  const SizedBox(width: AppSpacing.sm),
                  Expanded(
                    child: AppButton(
                      label: l10n.labCompareGo,
                      icon: Icons.compare_arrows_rounded,
                      expand: true,
                      onPressed: onCompare,
                    ),
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _StrategySheet extends StatelessWidget {
  const _StrategySheet({required this.catalog, required this.selected, this.mine = const []});

  final StrategyCatalog catalog;
  final String selected;

  /// R7d: استراتيجياتي (بعد الجاهزة)
  final List<CustomStrategySummary> mine;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return SafeArea(
      child: ListView(
        shrinkWrap: true,
        padding: const EdgeInsets.fromLTRB(AppSpacing.md, 0, AppSpacing.md, AppSpacing.md),
        children: [
          Semantics(header: true, child: Text(l10n.labChooseStrategy, style: context.textTheme.titleMedium)),
          const SizedBox(height: AppSpacing.xs),
          RadioGroup<String>(
            groupValue: selected,
            onChanged: (key) => Navigator.of(context).pop(key),
            child: Column(
              children: [
                for (final s in catalog.strategies)
                  RadioListTile<String>(
                    value: s.key,
                    contentPadding: EdgeInsets.zero,
                    title: Text(strategyPlainName(l10n, s.key, serverTitle: s.title)),
                    subtitle: Text(
                      [
                        if (strategyCategory(l10n, s) case final cat when cat.isNotEmpty) cat,
                        strategyDescription(l10n, s)
                      ].where((t) => t.isNotEmpty).join(' · '),
                    ),
                  ),
                if (mine.isNotEmpty) ...[
                  const SizedBox(height: AppSpacing.sm),
                  Align(alignment: AlignmentDirectional.centerStart, child: LabSectionTitle(l10n.myStrategies)),
                  for (final s in mine)
                    RadioListTile<String>(
                      value: s.key,
                      contentPadding: EdgeInsets.zero,
                      title: Text(s.name),
                      subtitle: Text(l10n.myStrategyLabel),
                    ),
                ],
              ],
            ),
          ),
        ],
      ),
    );
  }
}

/// R7d: قواعد استراتيجية المستخدم المختارة (جملة لكل جهة) + "Edit rules"
class _CustomRulesCard extends ConsumerWidget {
  const _CustomRulesCard({required this.strategy});

  final CustomStrategySummary strategy;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final text = context.textTheme;
    final offline = ref.watch(labConnectionProvider.select((c) => !c.online));
    final detail = ref.watch(customStrategyDetailProvider((id: strategy.id, version: strategy.version)));
    final def = detail.valueOrNull?.definition;
    final sentences = customRuleSentences(l10n, ref, strategy);
    final editable = strategy.isBuilder && def != null && def.editable;
    final Widget rules;
    if (sentences != null) {
      rules = Semantics(
        container: true,
        label: sentences.map(plainRuleText).join('. '),
        excludeSemantics: true,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (final line in sentences)
              Padding(
                  padding: const EdgeInsets.only(bottom: AppSpacing.xxs), child: Text(line, style: text.bodyMedium)),
          ],
        ),
      );
    } else if (detail.hasError && !detail.isLoading) {
      final err = detail.error;
      rules = Text(
        err is ApiException && err.isOffline ? l10n.myStrategyRulesOffline : l10n.myStrategyRulesError,
        style: text.bodyMedium,
      );
    } else {
      rules = const LoadingRegion(child: Skeleton(height: AppSpacing.huge, radius: AppRadii.card));
    }
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          rules,
          if (detail.valueOrNull?.valid == false)
            Text(l10n.myStrategyCantRun, style: text.bodySmall!.copyWith(color: context.colors.danger)),
          if (def != null && !def.editable) Text(l10n.myStrategyNotEditable, style: text.bodySmall),
          if (editable)
            Align(
              alignment: AlignmentDirectional.centerStart,
              child: AppButton.ghost(
                label: l10n.myStrategyEdit,
                icon: Icons.edit_outlined,
                compact: true,
                onPressed: offline ? null : () => context.pushCustomStrategyEditor(strategyId: strategy.id),
              ),
            ),
        ],
      ),
    );
  }
}
