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
import '../../signals/view_models/ai_setups_view_model.dart';
import '../../signals/widgets/ai_setup_widgets.dart';
import '../../../app/router/app_navigator.dart';
import '../../../core/data/low_data_mode.dart';
import '../../../core/widgets/low_data_pill.dart';
import '../data/caching_market_data_repository.dart';
import '../data/market_providers.dart';
import '../data/market_status.dart';
import '../models/market_models.dart';
import '../view_models/market_view_model.dart';
import '../widgets/feed_status_pill.dart';
import '../widgets/indicators_sheet.dart';
import '../widgets/last_updated_line.dart';
import '../widgets/market_hero.dart';
import '../widgets/market_status_pill.dart';
import '../widgets/price_chart.dart';

/// شاشة الأداة (الذهب، G1): السعر الحي، الرسم (نوع + إطار + مؤشرات + مستويات
/// AI setup حقيقي)، الـ setup الحالي، وتنبيهات الأداة. "Set alert" زر عائم تحت (سهل للإبهام).
class MarketScreen extends ConsumerWidget {
  const MarketScreen({super.key, required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final instruments = ref.watch(instrumentsProvider);
    final instrument = ref.watch(instrumentProvider(symbol));
    final gutter = AppSpacing.gutter(context);
    // R6a: التنبيهات على الخادم (بس لما الأداة محلولة من الخادم)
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

/// السعر الحي الكبير + تغيّر 24س + حالة السوق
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
            // R7a3: حالة السوق؛ لسّا مش معروفة = ولا شارة (ما في "Live" من
            // الاتصال لحالو)
            if (status != null) MarketStatusPill(status: status, realSource: true),
            if (showConnection) FeedStatusPill(status: connection),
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
    // R7a: الخطوط الوحيدة = مستويات الـ setup الحقيقي الحالي
    final aiSetup = ref.watch(currentAiSetupProvider(symbol));

    return AppCard(
      padding: const EdgeInsets.fromLTRB(AppSpacing.sm, AppSpacing.sm, AppSpacing.xs, AppSpacing.sm),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          // Wrap: بالخط الكبير زر المؤشرات بينزل لسطر تاني بدل ما يعصر أزرار النوع.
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
              _IndicatorsButton(symbol: symbol, count: view.indicators.length),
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
                      levels: aiSetup == null
                          ? null
                          : ChartLevels(entry: aiSetup.entry, stop: aiSetup.sl, target: aiSetup.tp),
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
