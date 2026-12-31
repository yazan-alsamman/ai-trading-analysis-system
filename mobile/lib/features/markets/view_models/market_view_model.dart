import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../models/indicator_math.dart';
import '../models/market_models.dart';

export '../models/indicator_math.dart' show ChartIndicator;

enum ChartType { candles, line, area }

/// حالة شاشة الأداة (إعدادات العرض بس - البيانات بـ providers تانية)
@immutable
final class MarketViewState {
  const MarketViewState({
    this.timeframe = Timeframe.h1,
    this.chartType = ChartType.candles,
    this.indicators = const {},
  });

  final Timeframe timeframe;
  final ChartType chartType;
  final Set<ChartIndicator> indicators;

  MarketViewState copyWith({
    Timeframe? timeframe,
    ChartType? chartType,
    Set<ChartIndicator>? indicators,
  }) =>
      MarketViewState(
        timeframe: timeframe ?? this.timeframe,
        chartType: chartType ?? this.chartType,
        indicators: indicators ?? this.indicators,
      );
}

/// ViewModel شاشة الأداة (لكل رمز instance، بينحذف لما الشاشة تتسكّر)
class MarketViewModel extends AutoDisposeFamilyNotifier<MarketViewState, String> {
  @override
  MarketViewState build(String symbol) => const MarketViewState();

  void setTimeframe(Timeframe timeframe) {
    if (timeframe != state.timeframe) state = state.copyWith(timeframe: timeframe);
  }

  void setChartType(ChartType type) {
    if (type != state.chartType) state = state.copyWith(chartType: type);
  }

  /// MOBILE-WORKSPACES: إعداد من مساحة العمل دفعة وحدة (null = بيضل المحلي)
  void applySetup({Timeframe? timeframe, ChartType? chartType, Set<ChartIndicator>? indicators}) {
    final next = state.copyWith(
      timeframe: timeframe,
      chartType: chartType,
      indicators: indicators == null ? null : Set.unmodifiable(indicators),
    );
    if (next.timeframe != state.timeframe ||
        next.chartType != state.chartType ||
        !setEquals(next.indicators, state.indicators)) {
      state = next;
    }
  }

  void toggleIndicator(ChartIndicator indicator) {
    final next = {...state.indicators};
    if (!next.remove(indicator)) next.add(indicator);
    state = state.copyWith(indicators: Set.unmodifiable(next));
  }
}

final marketViewModelProvider =
    NotifierProvider.autoDispose.family<MarketViewModel, MarketViewState, String>(MarketViewModel.new);
