import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/direction_text.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/price_flash.dart';
import '../../../l10n/app_localizations.dart';
import '../../alerts/view_models/alerts_view_model.dart';
import '../../alerts/widgets/alerts_section.dart';
import '../../alerts/widgets/set_alert_sheet.dart';
import '../../forecast/view_models/forecast_view_model.dart';
import '../../forecast/widgets/forecast_legend.dart';
import '../../forecast/widgets/forecast_toggle.dart';
import '../../risk/widgets/size_trade_sheet.dart';
import '../../signals/models/opportunity.dart';
import '../../signals/view_models/ai_setups_view_model.dart';
import '../../signals/widgets/ai_setup_widgets.dart';
import '../../../app/router/app_navigator.dart';
import '../../signals/widgets/request_analysis_sheet.dart';
import '../../../core/data/low_data_mode.dart';
import '../../../core/widgets/low_data_pill.dart';
import '../data/caching_market_data_repository.dart';
import '../data/instrument_resolver.dart';
import '../data/market_providers.dart';
import '../data/market_status.dart';
import '../models/instrument_catalog.dart';
import '../models/market_models.dart';
import '../view_models/market_view_model.dart';
import '../widgets/feed_status_pill.dart';
import '../widgets/indicators_sheet.dart';
import '../widgets/instrument_source_tag.dart';
import '../widgets/last_updated_line.dart';
import '../widgets/market_hero.dart';
import '../widgets/market_status_pill.dart';
import '../widgets/price_chart.dart';
import '../widgets/signal_summary.dart';

/// شاشة الأداة: السعر الحي، الرسم (نوع + إطار + مؤشرات + مناطق النموذج)،
/// خلاصة رأي النموذج، وتنبيهات الأداة. "Set alert" زر عائم تحت (سهل للإبهام).
class MarketScreen extends ConsumerWidget {
  const MarketScreen({super.key, required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final instruments = ref.watch(instrumentsProvider);
    final instrument = ref.watch(instrumentProvider(symbol));
    final gutter = AppSpacing.gutter(context);
    // R4: أداة حقيقية (أو مصدرها لسّا مش معروف) = بدون أي شي مبني على المحاكاة:
    // رأي النموذج، مناطق الخطة، التوقّع، "Size this trade"، "Request analysis"،
    // R6a: التنبيهات رجعت للأداة الحقيقية (على الخادم، `alerts` مفعّل)
    final simulatedOutput = ref.watch(showsSimulatedOutputProvider(symbol));
    final alertsAvailable = ref.watch(alertsAvailableProvider(symbol));

    final Widget body;
    if (instrument == null) {
      body = instruments.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        // H5a: بدون اتصال وما في شي محفوظ → حالة الـ offline (بتتحمّل لحالها)
        error: (error, __) => Center(
          child: error is MarketOfflineException
              ? EmptyState(
                  illustrated: true,
                  icon: Icons.cloud_off_outlined,
                  title: l10n.offlineBannerTitle,
                  message: l10n.marketOfflineNoCache,
                )
              : ErrorState(onRetry: () => ref.invalidate(instrumentsProvider)),
        ),
        // رمز مش موجود (رابط قديم مثلًا)
        data: (_) => Center(child: EmptyState(icon: Icons.search_off_rounded, title: l10n.chartEmpty)),
      );
    } else {
      body = ListView(
        padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.huge * 2),
        children: [
          _PriceBlock(instrument: instrument),
          const SizedBox(height: AppSpacing.md),
          _ChartCard(instrument: instrument),
          // R7a: setup حقيقي حالي → كرت صغير تحت الرسم (غير هيك ولا شي)
          _AiSetupUnderChart(symbol: symbol),
          if (simulatedOutput) ...[
            const SizedBox(height: AppSpacing.md),
            _ModelReadCard(instrument: instrument),
          ],
          if (alertsAvailable) ...[
            const SizedBox(height: AppSpacing.lg),
            AlertsSection(instrument: instrument),
          ],
        ],
      );
    }

    return Scaffold(
      floatingActionButton: instrument == null || !alertsAvailable
          ? null
          : FloatingActionButton.extended(
              onPressed: () => setAlertAndConfirm(context, instrument: instrument),
              icon: const Icon(Icons.add_alert_outlined),
              label: Text(l10n.setAlert),
            ),
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _Header(symbol: symbol),
            Expanded(child: body),
          ],
        ),
      ),
    );
  }
}

/// سهم الرجوع + الرمز (Hero من قائمة المتابعة) + الاسم الكامل
class _Header extends StatelessWidget {
  const _Header({required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    return Padding(
      padding: EdgeInsetsDirectional.fromSTEB(gutter - AppSpacing.sm, AppSpacing.xs, gutter, AppSpacing.xs),
      child: Row(
        children: [
          const PageBackButton(),
          const SizedBox(width: AppSpacing.xxs),
          Expanded(
            child: Semantics(
              header: true,
              label: '$symbol, ${l10n.instrumentName(symbol)}',
              excludeSemantics: true,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                mainAxisSize: MainAxisSize.min,
                children: [
                  MarketSymbolHero(symbol: symbol, style: context.textTheme.titleLarge!),
                  Text(l10n.instrumentName(symbol), style: context.textTheme.bodySmall),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// السعر الحي الكبير + تغيّر 24س + حالة التدفّق + شارة المحاكاة
class _PriceBlock extends ConsumerWidget {
  const _PriceBlock({required this.instrument});

  final Instrument instrument;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final quote = ref.watch(quoteProvider(instrument.symbol));
    final feed = ref.watch(instrumentFeedStatusProvider(instrument.symbol));
    // R7a3: أداة حقيقية = حالة السوق (جلسة + socket + عمر السعر)، مش الاتصال لحالو
    final status = ref.watch(marketStatusProvider(instrument.symbol));
    // معلومة الاتصال (Offline / Stale / Feed error) بتضل جنبها، وما بتكون "Live" أبدًا
    final connection = ref.watch(feedStatusProvider);
    final showConnection = status != null &&
        (connection == FeedStatus.offline || connection == FeedStatus.stale || connection == FeedStatus.error);
    // H5a: سعر محفوظ (بدون اتصال / المصدر فشل) → "Last updated" تحت الشارة؛
    // R4/R7a3: كمان لما السوق مسكّر أو السعر متأخر (وقت آخر سعر)
    final saved = ref.watch(marketShowingSavedProvider) ||
        (status != null ? status.kind != MarketStatusKind.live : feed == FeedStatus.marketClosed);
    final source = ref.watch(instrumentSourceKnownProvider(instrument.symbol));

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (quote == null)
          const LoadingRegion(child: Skeleton(width: AppSpacing.huge * 4, height: AppSpacing.xxxl))
        else
          Semantics(
            liveRegion: false,
            label: '${instrument.format(quote.price)}, '
                '${DirectionText.semanticLabel(l10n, quote.changePercent)} ${l10n.change24h}',
            excludeSemantics: true,
            child: Wrap(
              crossAxisAlignment: WrapCrossAlignment.end,
              spacing: AppSpacing.sm,
              runSpacing: AppSpacing.xxs,
              children: [
                PriceFlash(
                  price: quote.price,
                  text: instrument.format(quote.price),
                  style: context.type.numHero,
                  // R7a3: سوق مسكّر = بلا وميض
                  flash: !(status?.isClosed ?? false),
                ),
                Padding(
                  padding: const EdgeInsets.only(bottom: AppSpacing.xxs),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      DirectionText(value: quote.changePercent),
                      const SizedBox(width: AppSpacing.xxs),
                      Text(l10n.change24h, style: context.textTheme.labelSmall),
                    ],
                  ),
                ),
              ],
            ),
          ),
        const SizedBox(height: AppSpacing.xs),
        Wrap(
          spacing: AppSpacing.xs,
          runSpacing: AppSpacing.xs,
          children: [
            // U1: أداة حقيقية = الشارة لحالها (المصدر بوصفها الصوتي)، بدون
            // "Live" مكرّرة؛ المحاكاة بتضل شارتها "Simulated" متل ما هي
            // R7a3: أداة حقيقية = حالة السوق؛ المحاكاة = شارة التدفّق متل قبل؛
            // لسّا مش معروفة = ولا شارة (ما في "Live" من الاتصال لحالو)
            if (status != null)
              MarketStatusPill(status: status, realSource: true)
            else if (source == InstrumentSource.simulated)
              FeedStatusPill(status: feed),
            if (showConnection) FeedStatusPill(status: connection),
            if (source == InstrumentSource.simulated) InstrumentSourceTag(symbol: instrument.symbol),
            // H5b: أبطأ تحديث + شموع أقل - منقول
            if (ref.watch(lowDataModeProvider)) const LowDataPill(),
          ],
        ),
        if (saved && quote != null) ...[
          const SizedBox(height: AppSpacing.xxs),
          LastUpdatedLine(updatedAt: quote.time),
        ],
      ],
    );
  }
}

/// الرسم: شريط الأدوات (النوع + المؤشرات)، الرسم نفسه، وشرائح الإطار
class _ChartCard extends ConsumerWidget {
  const _ChartCard({required this.instrument});

  final Instrument instrument;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final symbol = instrument.symbol;
    final view = ref.watch(marketViewModelProvider(symbol));
    final vm = ref.read(marketViewModelProvider(symbol).notifier);
    final candles = ref.watch(liveCandlesProvider((symbol, view.timeframe)));
    // R4: أداة حقيقية = بدون مناطق خطة ولا توقّع محاكى
    final simulatedOutput = ref.watch(showsSimulatedOutputProvider(symbol));
    final shown = simulatedOutput ? ref.watch(_shownReadProvider(symbol)) : null;
    // R7a: على أداة حقيقية الخطوط الوحيدة = مستويات الـ setup الحقيقي الحالي
    final aiSetup = simulatedOutput ? null : ref.watch(currentAiSetupProvider(symbol));
    final forecast = simulatedOutput ? ref.watch(forecastViewModelProvider(symbol)) : null;

    return AppCard(
      padding: const EdgeInsets.fromLTRB(AppSpacing.sm, AppSpacing.sm, AppSpacing.xs, AppSpacing.sm),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Wrap: بالخط الكبير زر المؤشرات بينزل لسطر تاني بدل ما يعصر أزرار النوع.
          // "Forecast" هون بس (مش بـ sheet المؤشرات): مخرجات نموذج، مش مؤشر
          Wrap(
            alignment: WrapAlignment.spaceBetween,
            crossAxisAlignment: WrapCrossAlignment.center,
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xs,
            children: [
              SegmentedButton<ChartType>(
                showSelectedIcon: false,
                style: const ButtonStyle(tapTargetSize: MaterialTapTargetSize.padded),
                segments: [
                  ButtonSegment(
                    value: ChartType.candles,
                    icon: const Icon(Icons.candlestick_chart_outlined),
                    tooltip: l10n.chartCandles,
                  ),
                  ButtonSegment(
                    value: ChartType.line,
                    icon: const Icon(Icons.show_chart_rounded),
                    tooltip: l10n.chartLine,
                  ),
                  ButtonSegment(
                    value: ChartType.area,
                    icon: const Icon(Icons.area_chart_outlined),
                    tooltip: l10n.chartArea,
                  ),
                ],
                selected: {view.chartType},
                onSelectionChanged: (s) {
                  AppHaptics.selection();
                  vm.setChartType(s.first);
                },
              ),
              Wrap(
                spacing: AppSpacing.xs,
                runSpacing: AppSpacing.xs,
                crossAxisAlignment: WrapCrossAlignment.center,
                children: [
                  if (simulatedOutput) ForecastToggle(symbol: symbol),
                  _IndicatorsButton(symbol: symbol, count: view.indicators.length),
                ],
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.sm),
          AnimatedSwitcher(
            duration: context.motion(AppMotion.base),
            child: candles.when(
              skipLoadingOnRefresh: true,
              loading: () => const LoadingRegion(
                key: ValueKey('loading'),
                child: Skeleton(height: PriceChart.mainHeight, radius: AppRadii.card),
              ),
              // ارتفاع أدنى بدل ثابت: بالخط الكبير الرسالة بتطوّل الكرت بدل ما تفيض
              error: (error, __) => ConstrainedBox(
                key: const ValueKey('error'),
                constraints: const BoxConstraints(minHeight: PriceChart.mainHeight),
                child: Center(
                  // H5a: بدون اتصال وهالإطار مش محفوظ → شرح (مش رسم فاضي)، وبيتحمّل لحالو
                  child: error is MarketOfflineException
                      ? EmptyState(
                          icon: Icons.cloud_off_outlined,
                          title: l10n.offlineBannerTitle,
                          message: l10n.chartOfflineNoCache,
                        )
                      : ErrorState(
                          message: l10n.chartError,
                          onRetry: () => ref.invalidate(liveCandlesProvider((symbol, view.timeframe))),
                        ),
                ),
              ),
              data: (list) => list.isEmpty
                  ? ConstrainedBox(
                      key: const ValueKey('empty'),
                      constraints: const BoxConstraints(minHeight: PriceChart.mainHeight),
                      child: Center(
                        child: EmptyState(icon: Icons.candlestick_chart_outlined, title: l10n.chartEmpty),
                      ),
                    )
                  : PriceChart(
                      key: const ValueKey('chart'),
                      candles: list,
                      instrument: instrument,
                      timeframe: view.timeframe,
                      chartType: view.chartType,
                      indicators: view.indicators,
                      read: shown,
                      levels: aiSetup == null
                          ? null
                          : ChartLevels(entry: aiSetup.entry, stop: aiSetup.sl, target: aiSetup.tp),
                      forecast: forecast is ForecastReady ? forecast.path : null,
                      // H5b: Low data mode = بدون حركة الرسم
                      animated: !ref.watch(lowDataModeProvider),
                    ),
            ),
          ),
          const SizedBox(height: AppSpacing.sm),
          Semantics(
            label: l10n.timeframe,
            child: Wrap(
              spacing: AppSpacing.xs,
              runSpacing: AppSpacing.xs,
              children: [
                for (final tf in Timeframe.values)
                  ChoiceChip(
                    label: Text(tf.label, style: context.type.numSmall),
                    selected: view.timeframe == tf,
                    showCheckmark: false,
                    materialTapTargetSize: MaterialTapTargetSize.padded,
                    onSelected: (_) {
                      AppHaptics.selection();
                      vm.setTimeframe(tf);
                    },
                  ),
              ],
            ),
          ),
          // تحت شرائح الإطار: ظهوره ما بيزيح أدوات الرسم
          if (simulatedOutput) ForecastLegend(instrument: instrument),
        ],
      ),
    );
  }
}

/// R7a: "AI setup" تحت الرسم بس لما في setup حقيقي حالي (ARMED / ACTIVE)؛ الاشتراك
/// الحي بـ `ai_setups` طول ما الشاشة مفتوحة
class _AiSetupUnderChart extends ConsumerWidget {
  const _AiSetupUnderChart({required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (!ref.watch(aiSetupsAvailableProvider(symbol))) return const SizedBox.shrink();
    ref.watch(aiSetupsLiveProvider(symbol));
    final setup = ref.watch(currentAiSetupProvider(symbol));
    if (setup == null) return const SizedBox.shrink();
    final l10n = AppLocalizations.of(context)!;
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.md),
      child: AiSetupCard(
        setup: setup,
        symbol: symbol,
        title: l10n.aiSetupBadge,
        onTap: () => context.pushAiSetup(setup.setupId),
      ),
    );
  }
}

class _IndicatorsButton extends StatelessWidget {
  const _IndicatorsButton({required this.symbol, required this.count});

  final String symbol;
  final int count;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return Semantics(
      container: true,
      button: true,
      label: count == 0 ? l10n.indicators : l10n.indicatorsCount('$count'),
      onTap: () => showIndicatorsSheet(context, symbol: symbol),
      excludeSemantics: true,
      child: TextButton.icon(
        style: TextButton.styleFrom(minimumSize: const Size(AppSizes.minTap, AppSizes.minTap)),
        onPressed: () => showIndicatorsSheet(context, symbol: symbol),
        icon: Badge(
          isLabelVisible: count > 0,
          label: Text('$count'),
          backgroundColor: context.colors.accent,
          textColor: context.colors.onAccent,
          child: const Icon(Icons.tune_rounded),
        ),
        label: Text(l10n.indicators),
      ),
    );
  }
}

/// الرأي المرسوم: يلي اختاره المستخدم من الشرائح؛ وإلا (والتوقّع شغّال) رأي
/// إطار الرسم، يعني نفس الإشارة يلي التوقّع مبني عليها، فالمناطق وخلاصة الرأي
/// والتوقّع ما بيتناقضوا؛ وإلا الأقوى
final _shownReadProvider = Provider.autoDispose.family<Opportunity?, String>((ref, symbol) {
  final read = ref.watch(modelReadProvider(symbol)).valueOrNull;
  final (picked, forecastOn, chartTimeframe) = ref.watch(
    marketViewModelProvider(symbol).select((s) => (s.readTimeframe, s.showForecast, s.timeframe)),
  );
  if (read == null) return null;
  final selected = picked ?? (forecastOn ? chartTimeframe : null);
  if (selected != null) {
    final list = ref.watch(opportunitiesProvider(symbol)).valueOrNull ?? const [];
    for (final o in list) {
      if (o.timeframe == selected && o.isDetected) return o;
    }
  }
  return read.best;
});

class _ModelReadCard extends ConsumerWidget {
  const _ModelReadCard({required this.instrument});

  final Instrument instrument;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final symbol = instrument.symbol;
    final opportunities = ref.watch(opportunitiesProvider(symbol));
    final shown = ref.watch(_shownReadProvider(symbol));
    // R4: هالكرت بيبيّن على أداة محاكاة بس (أداة حقيقية = مخفي كله)
    final simulated = ref.watch(instrumentSourceProvider(symbol)) == InstrumentSource.simulated;

    return opportunities.when(
      skipLoadingOnRefresh: true,
      loading: () => const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 4, radius: AppRadii.card)),
      error: (_, __) => AppCard(child: ErrorState(onRetry: () => ref.invalidate(opportunitiesProvider(symbol)))),
      data: (list) => SignalSummary(
        instrument: instrument,
        opportunities: list,
        shown: shown,
        agreeing: shown == null ? 0 : list.where((o) => o.isDetected && o.direction == shown.direction).length,
        simulated: simulated,
        onShowRead: (tf) {
          AppHaptics.selection();
          ref.read(marketViewModelProvider(symbol).notifier).showRead(tf);
        },
        onSizeTrade: (read) => showSizeTradeSheet(context, instrument: instrument, read: read),
        onRequestAnalysis: () => showRequestAnalysisSheet(context, symbol: symbol, timeframe: shown?.timeframe),
      ),
    );
  }
}
