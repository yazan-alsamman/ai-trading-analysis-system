import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/database_providers.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../markets/data/market_providers.dart';
import '../models/calendar_filter.dart';
import '../models/calendar_models.dart';
import 'caching_calendar_repository.dart';

// ═══════════════════════════════════════════════════════════
// CalendarRepository - التقويم الاقتصادي (B6، docs/economic-calendar.md §5)
// ═══════════════════════════════════════════════════════════
//
// `GET /calendar/events?start=&end=&currencies=&min_impact=` (أي مستخدم داخل)
// و`GET /calendar/events/{event_key}/history` (404 = مش معروف). ولا مرة
// منبعت `as_of` (للأدمن بس). الأخطاء = ApiException (calendarFailureFrom بالشاشة).

abstract interface class CalendarRepository {
  Future<CalendarWeek> events(CalendarQuery query);

  /// كل نسخ الحدث، الأقدم أول
  Future<EventHistory> history(String eventKey);
}

final class ApiCalendarRepository implements CalendarRepository {
  ApiCalendarRepository(this._client);

  final ApiClient _client;

  static const String eventsPath = '/calendar/events';

  static String historyPath(String eventKey) => '$eventsPath/${Uri.encodeComponent(eventKey)}/history';

  static Never _unreadable() => throw const ApiException(ApiErrorKind.server, message: 'Calendar response not readable');

  @override
  Future<CalendarWeek> events(CalendarQuery query) => _client.get<CalendarWeek>(
        eventsPath,
        query: query.toQuery(),
        decode: (raw) => CalendarWeek.fromJson(Json.from(raw)) ?? _unreadable(),
      );

  @override
  Future<EventHistory> history(String eventKey) => _client.get<EventHistory>(
        historyPath(eventKey),
        decode: (raw) => EventHistory.fromJson(Json.from(raw)) ?? _unreadable(),
      );
}

/// المصدر: الخادم دايمًا
final calendarSourceRepositoryProvider =
    Provider<CalendarRepository>((ref) => ApiCalendarRepository(ref.watch(apiClientProvider)));

/// كاش التقويم (نفس قاعدة Drift)
final calendarCacheProvider = Provider<CalendarCache>((ref) => CalendarCache(ref.watch(appDatabaseProvider)));

/// يلي بتقرأه الشاشات: المصدر وفوقه الكاش (نفس مفتاح كاش الأخبار والسوق)
final calendarRepositoryProvider = Provider<CalendarRepository>(createCalendarRepository);

/// منطق [calendarRepositoryProvider] (الاختبارات بترجّعه)
CalendarRepository createCalendarRepository(Ref ref) {
  final source = ref.watch(calendarSourceRepositoryProvider);
  if (!ref.watch(marketCacheEnabledProvider)) return source;
  return CachingCalendarRepository(
    source: source,
    cache: ref.watch(calendarCacheProvider),
    isOffline: () => ref.read(networkStatusProvider) == NetworkStatus.offline,
    clock: ref.watch(marketCacheClockProvider),
  );
}
