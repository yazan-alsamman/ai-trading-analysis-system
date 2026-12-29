import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_page.dart';
import 'package:trading_app/features/volatility/data/volatility_repository.dart';
import 'package:trading_app/features/volatility/models/volatility_models.dart';

/// MOBILE-VOLATILITY: يوم جاهز بشكل `VolatilityToday` / `VolatilityRead` (للاختبارات بس)
Map<String, Object?> volatilityDayJson({
  String instrumentId = 'gold-id',
  String day = '2026-10-21',
  String level = 'normal',
  Map<String, String>? levelLabel = const {'ar': 'عادي', 'en': 'Normal'},
  double? expectedMovePct = 1.1,
  Map<String, Object?>? rangePct = const {'p20': 0.6, 'p50': 0.9, 'p80': 1.4},
  Map<String, Object?>? rangeUsd = const {'p20': 24.47, 'p50': 36.71, 'p80': 57.1},
  Map<String, Object?>? costRegime,
  List<Map<String, Object?>> news = const [
    {'ts': '2026-10-21T12:30:00Z', 'title': 'CPI m/m', 'top3': true},
  ],
  String? createdAt = '2026-10-21T06:05:00Z',
}) =>
    {
      'instrument_id': instrumentId,
      'day': day,
      'status': 'ok',
      'reason': null,
      'window': '02:00-16:45 America/New_York',
      'model': 'vol-xau-1.0.0',
      'expected_move_pct': expectedMovePct,
      'range_pct': rangePct,
      'range_usd': rangeUsd,
      'level': level,
      'level_label': levelLabel,
      'cost_regime': costRegime,
      'news': news,
      'request_id': 'req-1',
      'created_at': createdAt,
    };

/// `status: pending` بشكل الخادم
Map<String, Object?> volatilityPendingJson(String reason, {String day = '2026-10-21'}) => {
      'instrument_id': 'gold-id',
      'day': day,
      'status': 'pending',
      'reason': reason,
      'window': '02:00-16:45 America/New_York',
      'news': <Object?>[],
    };

/// خادم بالذاكرة: [todayJson] = جواب اليوم، [days] = السجل (الأحدث أول).
/// [error] / [historyError] = بيرمي بدل الجواب. [todayCalls] / [historyOffsets]
/// بيسجّلوا الطلبات.
class FakeVolatilityRepository implements VolatilityRepository {
  FakeVolatilityRepository({Map<String, Object?>? today, List<Map<String, Object?>>? days})
      : todayJson = today ?? volatilityPendingJson('not_received'),
        days = days ?? [];

  Map<String, Object?> todayJson;
  final List<Map<String, Object?>> days;
  Object? error;
  Object? historyError;

  /// [historyError] لصفحة بعد الأولى بس
  Object? moreError;
  int todayCalls = 0;
  final List<int> historyOffsets = [];

  @override
  Future<VolatilityToday> today(String instrumentId) async {
    todayCalls++;
    if (error != null) throw error!;
    return VolatilityToday.fromJson(Json(todayJson))!;
  }

  @override
  Future<ApiPage<VolatilityDay>> history(String instrumentId, {int offset = 0, int limit = historyPageSize}) async {
    historyOffsets.add(offset);
    if (historyError != null) throw historyError!;
    if (offset > 0 && moreError != null) throw moreError!;
    final slice = days.skip(offset).take(limit).toList();
    return ApiPage.fromJson<VolatilityDay>(
      {'items': slice, 'total': days.length, 'limit': limit, 'offset': offset},
      VolatilityDay.fromJson,
    )!;
  }
}

/// [count] أيام متتالية (الأحدث أول) لاختبار الصفحات والرسم
List<Map<String, Object?>> volatilityDays(int count, {DateTime? newest}) {
  final start = newest ?? DateTime.utc(2026, 10, 20);
  return [
    for (var i = 0; i < count; i++)
      volatilityDayJson(
        day: VolatilityDay.dayText(DateTime.utc(start.year, start.month, start.day - i)),
        rangeUsd: {'p20': 20.0 + i % 7, 'p50': 30.0 + i % 7, 'p80': 50.0 + i % 7},
      ),
  ];
}
