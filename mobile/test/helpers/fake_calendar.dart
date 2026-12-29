import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_time.dart';
import 'package:trading_app/features/calendar/data/calendar_repository.dart';
import 'package:trading_app/features/calendar/models/calendar_filter.dart';
import 'package:trading_app/features/calendar/models/calendar_models.dart';

/// MOBILE-CALENDAR: حدث بشكل `EventRead` (للاختبارات بس)
Map<String, Object?> calendarEventJson({
  String key = 'evt-1',
  String title = 'CPI m/m',
  String currency = 'USD',
  String impact = 'high',
  DateTime? at,
  bool noTime = false,
  String? day,
  String? timeLabel,
  String? actual,
  String? forecast,
  String? previous,
  double? actualValue,
  double? forecastValue,
  double? previousValue,
  DateTime? fetchedAt,
}) {
  final when = noTime ? null : (at ?? DateTime.utc(2026, 10, 21, 12, 30));
  final d = day ??
      (when == null
          ? '2026-10-21'
          : '${when.year}-${when.month.toString().padLeft(2, '0')}-${when.day.toString().padLeft(2, '0')}');
  return {
    'event_key': key,
    'scheduled_at': when == null ? null : toIsoUtc(when),
    'scheduled_date': d,
    'time_label': timeLabel,
    'currency': currency,
    'impact': impact,
    'title': title,
    'actual': actual,
    'forecast': forecast,
    'previous': previous,
    'actual_value': actualValue,
    'forecast_value': forecastValue,
    'previous_value': previousValue,
    'fetched_at': toIsoUtc(fetchedAt ?? DateTime.utc(2026, 10, 20, 9)),
    'source': 'forexfactory_live',
  };
}

/// خادم تقويم بالذاكرة: [rows] بشكل الـ API، بيصفّي متل الخادم (الفترة،
/// العملات، `min_impact`). [error] / [historyError] = بيرمي بدل الجواب.
/// [queries] بيسجّل كل طلب.
class FakeCalendarRepository implements CalendarRepository {
  FakeCalendarRepository({List<Map<String, Object?>>? rows, Map<String, List<Map<String, Object?>>>? histories})
      : rows = rows ?? [],
        histories = histories ?? {};

  final List<Map<String, Object?>> rows;
  final Map<String, List<Map<String, Object?>>> histories;
  Object? error;
  Object? historyError;
  final List<CalendarQuery> queries = [];
  final List<String> historyRequests = [];

  @override
  Future<CalendarWeek> events(CalendarQuery query) async {
    queries.add(query);
    if (error case final e?) throw e;
    final events = mapValid(rows, (r) => EconomicEvent.fromJson(Json(r)));
    return CalendarWeek(
      start: query.start,
      end: query.end,
      events: [
        for (final e in events)
          if (_inRange(e, query) &&
              (query.currencies == CalendarFilter.allCurrenciesCode || e.currency == query.currencies) &&
              e.impact.index >= query.minImpact.index)
            e,
      ],
    );
  }

  static bool _inRange(EconomicEvent e, CalendarQuery q) {
    final at = e.scheduledAt;
    if (at != null) return !at.isBefore(q.start) && at.isBefore(q.end);
    // بلا وقت: يومه (منتصف ليل UTC) ضمن الفترة، متل الخادم تقريبًا
    final day = e.scheduledDate;
    return !day.isBefore(DateTime.utc(q.start.year, q.start.month, q.start.day)) && day.isBefore(q.end);
  }

  @override
  Future<EventHistory> history(String eventKey) async {
    historyRequests.add(eventKey);
    if (historyError case final e?) throw e;
    final versions = histories[eventKey];
    if (versions == null) {
      final row = rows.where((r) => r['event_key'] == eventKey).firstOrNull;
      if (row == null) throw StateError('unknown event $eventKey');
      return EventHistory(eventKey: eventKey, versions: [EconomicEvent.fromJson(Json(row))!]);
    }
    return EventHistory(eventKey: eventKey, versions: mapValid(versions, (r) => EconomicEvent.fromJson(Json(r))));
  }
}
