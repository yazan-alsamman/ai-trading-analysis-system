import 'dart:convert';

import 'package:drift/drift.dart';

import '../../../core/data/json.dart';
import '../../../core/database/app_database.dart';
import '../../../core/database/app_database_holder.dart';
import '../../../core/database/cache_support.dart';
import '../../../core/network/api_exception.dart';
import '../../markets/data/market_cache.dart';
import '../models/calendar_filter.dart';
import '../models/calendar_models.dart';
import 'calendar_repository.dart';

/// MOBILE-CALENDAR: آخر جواب لكل طلب (جدول `cached_calendar`)، بشكل الـ API.
/// بيضل آخر [maxEntries] بس (الأقدم بينمسح). مش خاص بمستخدم.
class CalendarCache {
  CalendarCache(this._db, {this.maxEntries = 24});

  final AppDatabaseHolder _db;
  final int maxEntries;

  static String eventsKey(CalendarQuery query) => 'events:${query.cacheKey}';

  static String historyKey(String eventKey) => 'history:$eventKey';

  Future<void> save(String key, Map<String, Object?> json, DateTime at) =>
      _db.run((db) => db.transaction(() async {
            await db.into(db.cachedCalendar).insertOnConflictUpdate(
                  CachedCalendarCompanion.insert(key: key, payload: jsonEncode(json), savedAt: at.toUtc().millisecondsSinceEpoch),
                );
            final rows = await (db.select(db.cachedCalendar)..orderBy([(r) => OrderingTerm.desc(r.savedAt)])).get();
            final stale = [for (final r in rows.skip(maxEntries)) r.key];
            if (stale.isNotEmpty) await (db.delete(db.cachedCalendar)..where((r) => r.key.isIn(stale))).go();
          }));

  Future<Cached<Json>?> read(String key) => _db.run((db) async {
        final row = await (db.select(db.cachedCalendar)..where((r) => r.key.equals(key))).getSingleOrNull();
        if (row == null) return null;
        try {
          final json = Json.from(jsonDecode(row.payload));
          return json == null ? null : Cached(json, DateTime.fromMillisecondsSinceEpoch(row.savedAt, isUtc: true));
        } on FormatException {
          return null;
        }
      });

  /// عدد النسخ المحفوظة (الاختبارات)
  Future<int> count() => _db.run((db) async => (await db.select(db.cachedCalendar).get()).length);
}

/// Decorator فوق أي [CalendarRepository] - نفس نمط الأخبار (H5b): الجواب
/// الحي بينحفظ بالخلفية؛ بلا اتصال، أو لما الخادم ما بيرد (شبكة / مهلة / 5xx /
/// 429)، بيرجع المحفوظ لنفس الطلب مع وقت حفظه. 401 / 403 / 404 / 422 بيوصلوا
/// للشاشة متل ما هنن (ولا مرة منخبّيهن ورا نسخة قديمة).
class CachingCalendarRepository with BackgroundCacheWrites implements CalendarRepository {
  CachingCalendarRepository({
    required this.source,
    required this.cache,
    required this.isOffline,
    DateTime Function()? clock,
  }) : _clock = clock ?? DateTime.now;

  final CalendarRepository source;
  final CalendarCache cache;
  final bool Function() isOffline;
  final DateTime Function() _clock;

  @override
  String get cacheLabel => 'CalendarCache';

  static bool _servedFromCache(Object error) =>
      error is ApiException &&
      (error.isOffline ||
          error.kind == ApiErrorKind.server ||
          error.kind == ApiErrorKind.rateLimited ||
          error.kind == ApiErrorKind.unknown);

  Future<T> _withCache<T>({
    required String key,
    required Future<T> Function() live,
    required Map<String, Object?> Function(T value) toJson,
    required T? Function(Json json, DateTime savedAt) fromCache,
  }) async {
    Future<T> saved(Object error) async {
      final cached = await readSafely(() => cache.read(key));
      final value = cached == null ? null : fromCache(cached.value, cached.updatedAt);
      if (value == null) throw error;
      return value;
    }

    if (isOffline()) return saved(const NoSavedDataException());
    try {
      final value = await live();
      writeInBackground(() => cache.save(key, toJson(value), _clock()));
      return value;
    } catch (error) {
      if (!_servedFromCache(error)) rethrow;
      return saved(error);
    }
  }

  @override
  Future<CalendarWeek> events(CalendarQuery query) => _withCache<CalendarWeek>(
        key: CalendarCache.eventsKey(query),
        live: () => source.events(query),
        toJson: (week) => week.toJson(),
        fromCache: (json, at) => CalendarWeek.fromJson(json)?.copyWith(savedAt: at),
      );

  @override
  Future<EventHistory> history(String eventKey) => _withCache<EventHistory>(
        key: CalendarCache.historyKey(eventKey),
        live: () => source.history(eventKey),
        toJson: (history) => history.toJson(),
        fromCache: (json, at) => EventHistory.fromJson(json)?.withSavedAt(at),
      );
}
