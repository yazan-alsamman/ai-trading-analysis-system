import 'package:flutter/foundation.dart';

import '../../markets/models/market_models.dart';
import '../../markets/view_models/market_view_model.dart';
import 'workspace.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-WORKSPACES: ربط أول لوحة بمساحة العمل برسم الذهب على الـ Home
// ═══════════════════════════════════════════════════════════
//
// القراءة: من `state.panels[0]` بس: `timeframe` (1m · 15m · 1h · 4h · 1d؛
// 5m ما عنا = بيضل المحلي)، `chart_type` (candles · line · area؛ heikin_ashi و
// bars ما عنا = بيضل المحلي)، والمؤشرات `sma · ema · bollinger · rsi · macd`
// (`visible: false` = مطفي). أي شي تاني بينترك بهدوء (رمز تاني، لوحات تانية،
// مؤشرات واستراتيجيات ورسومات ما منعرضها).
//
// الكتابة ([applyChartChange]): بس الشي يلي غيّره المستخدم على الـ Home، فوق
// نسخة من الـ state الخام. المؤشر يلي انطفى: كل عناصره بهالاسم بتنشال؛ يلي
// اشتغل: عناصره المخفية بترجع `visible: true`، وإذا ما في ولا وحد بينضاف واحد
// بقيم التطبيق (SMA 20، EMA 50، Bollinger 20 / 2، RSI 14، MACD 12 / 26 / 9) و
// id جديد مش مستعمل بكل المساحة. باقي المؤشرات (وقيمها وألوانها) ما بتنلمس.

/// اسم المؤشر بالخادم (`GET /indicators`) ↔ مؤشرات رسم التطبيق
const Map<String, ChartIndicator> kWorkspaceIndicatorNames = {
  'sma': ChartIndicator.sma,
  'ema': ChartIndicator.ema,
  'bollinger': ChartIndicator.bollinger,
  'rsi': ChartIndicator.rsi,
  'macd': ChartIndicator.macd,
};

/// قيم المؤشر يلي التطبيق بيرسمه فيها (لعنصر جديد بالمساحة)
Map<String, Object?> workspaceIndicatorParams(ChartIndicator indicator) => switch (indicator) {
      ChartIndicator.sma => {'length': 20},
      ChartIndicator.ema => {'length': 50},
      ChartIndicator.bollinger => {'length': 20, 'std': 2.0},
      ChartIndicator.rsi => {'length': 14},
      ChartIndicator.macd => {'fast': 12, 'slow': 26, 'signal': 9},
    };

String workspaceIndicatorName(ChartIndicator indicator) =>
    kWorkspaceIndicatorNames.entries.firstWhere((e) => e.value == indicator).key;

/// الحد الأعلى للمؤشرات بلوحة وحدة (الخادم: 422 فوقه)
const int kWorkspaceMaxIndicators = 10;

/// شو بيقدر رسم الذهب ياخد من أول لوحة (null = ما في / مش مدعوم → بيضل المحلي)
@immutable
final class ChartSetup {
  const ChartSetup({this.timeframe, this.chartType, this.indicators});

  final Timeframe? timeframe;
  final ChartType? chartType;

  /// null = ما في لوحة؛ فاضي = ولا مؤشر من يلي منعرضهن شغّال
  final Set<ChartIndicator>? indicators;

  @override
  bool operator ==(Object other) =>
      other is ChartSetup &&
      other.timeframe == timeframe &&
      other.chartType == chartType &&
      setEquals(other.indicators, indicators);

  @override
  int get hashCode => Object.hash(timeframe, chartType, Object.hashAllUnordered(indicators ?? const {}));
}

ChartType? _chartTypeFromApi(Object? value) => switch (value) {
      'candles' => ChartType.candles,
      'line' => ChartType.line,
      'area' => ChartType.area,
      _ => null,
    };

String chartTypeApiValue(ChartType type) => switch (type) {
      ChartType.candles => 'candles',
      ChartType.line => 'line',
      ChartType.area => 'area',
    };

Map<String, Object?>? _firstPanel(Map<String, Object?> state) {
  final panels = state['panels'];
  if (panels is! List || panels.isEmpty) return null;
  final first = panels.first;
  return first is Map<String, Object?> ? first : null;
}

/// إعداد الرسم من أول لوحة بالمساحة
ChartSetup readChartSetup(Map<String, Object?> state) {
  final panel = _firstPanel(state);
  if (panel == null) return const ChartSetup();
  final tf = panel['timeframe'];
  final on = <ChartIndicator>{};
  final list = panel['indicators'];
  if (list is List) {
    for (final item in list) {
      if (item is! Map) continue;
      final indicator = kWorkspaceIndicatorNames[item['name']];
      if (indicator == null) continue;
      if (item['visible'] == false) continue;
      on.add(indicator);
    }
  }
  return ChartSetup(
    timeframe: tf is String ? Timeframe.fromApi(tf) : null,
    chartType: _chartTypeFromApi(panel['chart_type']),
    indicators: Set.unmodifiable(on),
  );
}

/// تغيير المستخدم على رسم الـ Home (بس يلي تغيّر فعلًا)
@immutable
final class ChartChange {
  const ChartChange({this.timeframe, this.chartType, this.indicators = const {}});

  final Timeframe? timeframe;
  final ChartType? chartType;

  /// مؤشر → شغّال / مطفي
  final Map<ChartIndicator, bool> indicators;

  bool get isEmpty => timeframe == null && chartType == null && indicators.isEmpty;

  /// الفرق بين إعدادين للرسم
  static ChartChange between(MarketViewState before, MarketViewState after) => ChartChange(
        timeframe: before.timeframe == after.timeframe ? null : after.timeframe,
        chartType: before.chartType == after.chartType ? null : after.chartType,
        indicators: {
          for (final i in ChartIndicator.values)
            if (before.indicators.contains(i) != after.indicators.contains(i)) i: after.indicators.contains(i),
        },
      );

  /// تغيير أحدث فوق هاد (الأحدث بيغلب)
  ChartChange then(ChartChange next) => ChartChange(
        timeframe: next.timeframe ?? timeframe,
        chartType: next.chartType ?? chartType,
        indicators: {...indicators, ...next.indicators},
      );

  @override
  bool operator ==(Object other) =>
      other is ChartChange &&
      other.timeframe == timeframe &&
      other.chartType == chartType &&
      mapEquals(other.indicators, indicators);

  @override
  int get hashCode => Object.hash(timeframe, chartType, Object.hashAllUnordered(indicators.entries.map((e) => (e.key, e.value))));
}

/// كل الـ ids المستعملة بالمساحة (لوحات، مؤشرات، استراتيجيات، رسومات): لازم
/// تكون فريدة بكل المساحة
Set<String> _usedIds(Map<String, Object?> state) {
  final ids = <String>{};
  final panels = state['panels'];
  if (panels is! List) return ids;
  for (final panel in panels) {
    if (panel is! Map) continue;
    if (panel['id'] case final String id) ids.add(id);
    for (final key in const ['indicators', 'strategies', 'drawings']) {
      final items = panel[key];
      if (items is! List) continue;
      for (final item in items) {
        if (item is Map && item['id'] is String) ids.add(item['id'] as String);
      }
    }
  }
  return ids;
}

String _freshId(Set<String> used, String name) {
  var n = 1;
  while (used.contains('m-$name-$n')) {
    n++;
  }
  final id = 'm-$name-$n';
  used.add(id);
  return id;
}

/// نسخة من [state] فيها [change] على أول لوحة بس. كل شي تاني (لوحات، رسومات،
/// قائمة متابعة، حقول مش معروفة) بيرجع متل ما هو. ما في لوحة → نفس النسخة.
Map<String, Object?> applyChartChange(Map<String, Object?> state, ChartChange change) {
  final next = deepCopyJson(state) as Map<String, Object?>;
  final panel = _firstPanel(next);
  if (panel == null || change.isEmpty) return next;

  if (change.timeframe case final tf?) panel['timeframe'] = tf.apiValue;
  if (change.chartType case final type?) panel['chart_type'] = chartTypeApiValue(type);

  if (change.indicators.isNotEmpty) {
    final raw = panel['indicators'];
    final list = <Object?>[if (raw is List) ...raw];
    final used = _usedIds(next);
    for (final MapEntry(key: indicator, value: on) in change.indicators.entries) {
      final name = workspaceIndicatorName(indicator);
      bool matches(Object? item) => item is Map && item['name'] == name;
      if (!on) {
        list.removeWhere(matches);
        continue;
      }
      final existing = list.where(matches).toList();
      if (existing.isNotEmpty) {
        for (final item in existing) {
          (item as Map)['visible'] = true;
        }
        continue;
      }
      // الخادم بيرفض أكتر من 10: المحلي بيضل، والمساحة ما بتتغيّر بهالمؤشر
      if (list.length >= kWorkspaceMaxIndicators) continue;
      list.add(<String, Object?>{
        'id': _freshId(used, name),
        'name': name,
        'params': workspaceIndicatorParams(indicator),
        'visible': true,
        'color': null,
      });
    }
    panel['indicators'] = list;
  }
  return next;
}
