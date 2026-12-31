import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/low_data_mode.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../../signals/view_models/ai_setups_view_model.dart';
import '../data/caching_market_data_repository.dart';
import '../data/market_providers.dart';
import '../models/market_models.dart';
import '../view_models/market_view_model.dart';
import '../../workspaces/view_models/workspace_sync_view_model.dart';
import 'indicators_sheet.dart';
import 'price_chart.dart';

// ═══════════════════════════════════════════════════════════
// G2: رسم الذهب (انتقل من شاشة الأداة المحذوفة لـ Home، نفس الميزات): نوع
// الرسم، المؤشرات (sheet)، الأطر 1m · 15m · 1h · 4h · 1D، مستويات الـ AI setup
// الحقيقي، الشمعة الحيّة، القراءة بالضغط المطوّل. جزئين حتى الـ Home يعطي
// الرسم الارتفاع الباقي: [ChartControls] (الأدوات + الأطر) و [ChartBody].
// ═══════════════════════════════════════════════════════════

/// شريط الأدوات (النوع + المؤشرات) وتحته شرائح الإطار
class ChartControls extends ConsumerWidget {
  const ChartControls({super.key, required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final view = ref.watch(marketViewModelProvider(symbol));
    final vm = ref.read(marketViewModelProvider(symbol).notifier);
    // MOBILE-WORKSPACES: مزامنة الإطار / النوع / المؤشرات مع مساحة العمل الافتراضية
    // (بتضل شغّالة طول ما الأدوات ظاهرة؛ بلا حساب / اتصال = الإعدادات المحلية)
    ref.watch(workspaceSyncProvider(symbol));

    return Column(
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
        const SizedBox(height: AppSpacing.xs),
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
    );
  }
}

/// الرسم نفسه بحالاته (تحميل / خطأ / بلا اتصال / فاضي). [height] = ارتفاع الرسم
/// الرئيسي (لوحات RSI / MACD تحته فوقه).
///
/// الاشتراك الحي (ref-counted بالـ WebSocket): الشموع بتنراقب بس لما الرسم ظاهر
/// (`TickerMode`: تبويب مخفي أو شاشة فوقه = مطفي) → الـ provider بينحذف والاشتراك
/// بيتسكّر، متل ما كانت شاشة الأداة لما تتسكّر. لما يرجع يبيّن: آخر شموع بتضل
/// ظاهرة لحد ما يوصل التحميل الجديد (ولا skeleton).
class ChartBody extends ConsumerStatefulWidget {
  const ChartBody({super.key, required this.instrument, this.height = PriceChart.mainHeight});

  final Instrument instrument;
  final double height;

  @override
  ConsumerState<ChartBody> createState() => _ChartBodyState();
}

class _ChartBodyState extends ConsumerState<ChartBody> {
  /// آخر شموع ظاهرة (لأي مفتاح)
  ({(String, Timeframe) key, List<Candle> candles})? _last;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final instrument = widget.instrument;
    final symbol = instrument.symbol;
    final view = ref.watch(marketViewModelProvider(symbol));
    final key = (symbol, view.timeframe);
    final visible = TickerMode.valuesOf(context).enabled;
    final last = _last;
    final kept = last != null && last.key == key ? last.candles : null;

    AsyncValue<List<Candle>> candles;
    if (visible) {
      candles = ref.watch(liveCandlesProvider(key));
      if (candles.valueOrNull case final list?) {
        _last = (key: key, candles: list);
      } else if (candles.isLoading && kept != null) {
        candles = AsyncData(kept);
      }
    } else {
      candles = kept != null ? AsyncData(kept) : const AsyncLoading();
    }
    // R7a: الخطوط الوحيدة = مستويات الـ setup الحقيقي الحالي
    final aiSetup = ref.watch(currentAiSetupProvider(symbol));
    final height = widget.height;

    return AnimatedSwitcher(
      duration: context.motion(AppMotion.base),
      child: candles.when(
        skipLoadingOnRefresh: true,
        loading: () => LoadingRegion(
          key: const ValueKey('loading'),
          child: Skeleton(height: height, radius: AppRadii.card),
        ),
        // ارتفاع أدنى بدل ثابت: بالخط الكبير الرسالة بتطوّل المكان بدل ما تفيض
        error: (error, __) => ConstrainedBox(
          key: const ValueKey('error'),
          constraints: BoxConstraints(minHeight: height),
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
                    onRetry: () => ref.invalidate(liveCandlesProvider(key)),
                  ),
          ),
        ),
        data: (list) => list.isEmpty
            ? ConstrainedBox(
                key: const ValueKey('empty'),
                constraints: BoxConstraints(minHeight: height),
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
                height: height,
                levels: aiSetup == null ? null : ChartLevels(entry: aiSetup.entry, stop: aiSetup.sl, target: aiSetup.tp),
                // H5b: Low data mode = بدون حركة الرسم
                animated: !ref.watch(lowDataModeProvider),
              ),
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
