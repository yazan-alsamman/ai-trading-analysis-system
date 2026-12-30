import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_exception.dart';
import 'strategy_lab_models.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-14: مقارنة الاختبارات (`POST /backtests/compare`، docs/backtesting.md):
// 2–6 من اختباراتك **المكتملة** → الأرقام جنب بعض + رأس المال مطبّع على 100.
// ═══════════════════════════════════════════════════════════

/// حدود العقد (`CompareRequest.ids`: min 2، max 6، مختلفين)
const int kCompareMin = 2;
const int kCompareMax = 6;

/// المكتمل بس بينختار
bool canPickForCompare(BacktestRun run) => run.status == BacktestStatus.completed;

/// اختيار / إلغاء [run]: غير مكتمل أو فوق [kCompareMax] = نفس الاختيار
Set<String> toggleCompare(Set<String> picked, BacktestRun run) {
  if (picked.contains(run.id)) return {...picked}..remove(run.id);
  if (!canPickForCompare(run) || picked.length >= kCompareMax) return picked;
  return {...picked, run.id};
}

/// "قارن" مفعّل؟
bool canCompare(int count) => count >= kCompareMin && count <= kCompareMax;

/// `CompareResponse.items` → اختبارات مكتملة بنفس ترتيب الطلب. كل عنصر بيتقرا
/// بنفس [BacktestRun.fromJson] (`equity` = مطبّع، 100 بالبداية).
List<BacktestRun> parseCompareResponse(Object? raw) {
  final items = [
    for (final item in Json.from(raw)?.objects('items') ?? const <Json>[])
      if (BacktestRun.fromJson({...item.raw, 'status': BacktestStatus.completed.name}) case final run?) run,
  ];
  if (items.length < kCompareMin) {
    throw const ApiException(ApiErrorKind.server, message: 'Compare response not readable');
  }
  return items;
}

/// صفوف الأرقام (بترتيب العرض) وأي اتجاه أحسن
enum CompareMetric {
  totalReturn,
  maxDrawdown,
  winRate,
  profitFactor,
  averageTrade,
  trades;

  /// null = ما في "أحسن" (عدد الصفقات)
  bool? get higherIsBetter => switch (this) {
        CompareMetric.trades => null,
        // سالب بالعقد (−8.1 أحسن من −20)؛ منقارن القيمة المطلقة
        CompareMetric.maxDrawdown => false,
        _ => true,
      };

  /// القيمة للمقارنة. اختبار بلا صفقات ([hasNoTrades]): ما إلو أداء (عائده
  /// 0% وتراجعه 0% مش نتيجة)، فـ null لكل مقياس إلا عدد الصفقات.
  double? of(BacktestRun run) {
    final m = run.metrics;
    if (m == null) return null;
    if (this != CompareMetric.trades && hasNoTrades(run)) return null;
    return switch (this) {
      CompareMetric.totalReturn => m.totalReturnPct,
      CompareMetric.maxDrawdown => m.maxDrawdownPct?.abs(),
      CompareMetric.winRate => m.winRatePct,
      CompareMetric.profitFactor => m.profitFactor,
      CompareMetric.averageTrade => run.moneyCurrency == null ? null : m.averageTrade,
      CompareMetric.trades => m.trades?.toDouble(),
    };
  }
}

/// اختبار مكتمل بلا ولا صفقة (`trades == 0`): بيبيّن "لا توجد صفقات" وما بياخد
/// ★ "الأفضل" بأي صف
bool hasNoTrades(BacktestRun run) => run.metrics?.trades == 0;

/// أماكن الأحسن بالصف (التعادل = الكل). فاضي لما ما في "أحسن"، أو أقل من قيمتين،
/// أو كل القيم متساوية (ولا وحدة أحسن من التانية).
@visibleForTesting
Set<int> bestIndexes(List<double?> values, {required bool? higherIsBetter}) {
  if (higherIsBetter == null) return const {};
  final known = [
    for (var i = 0; i < values.length; i++)
      if (values[i] case final v? when v.isFinite) (i, v),
  ];
  if (known.length < 2) return const {};
  final best = known.map((e) => e.$2).reduce((a, b) => higherIsBetter ? (a > b ? a : b) : (a < b ? a : b));
  if (known.every((e) => e.$2 == best)) return const {};
  return {for (final (i, v) in known) if (v == best) i};
}

/// أماكن الأحسن لـ [metric] بين [runs]
Set<int> bestOf(CompareMetric metric, List<BacktestRun> runs) =>
    bestIndexes([for (final r in runs) metric.of(r)], higherIsBetter: metric.higherIsBetter);
