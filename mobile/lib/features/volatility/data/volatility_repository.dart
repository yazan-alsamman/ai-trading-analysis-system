import 'dart:convert';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../../core/data/json.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/cache_support.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_page.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/storage/preferences_provider.dart';
import '../models/volatility_models.dart';

// ═══════════════════════════════════════════════════════════
// VolatilityRepository - حركة الذهب المتوقعة اليوم (B13، docs/ai-contract.md §14)
// ═══════════════════════════════════════════════════════════
//
// `GET /ai/volatility/today?instrument_id=` (أي مستخدم داخل): اليوم المحفوظ، أو
// `status: pending` مع السبب. `GET /ai/volatility?instrument_id=&limit=&offset=`:
// الأيام المحفوظة، الأحدث أول. 404 = أداة مش معروفة. الأخطاء = ApiException.

abstract interface class VolatilityRepository {
  Future<VolatilityToday> today(String instrumentId);

  /// الأيام المحفوظة، الأحدث أول
  Future<ApiPage<VolatilityDay>> history(String instrumentId, {int offset = 0, int limit = historyPageSize});
}

/// حجم صفحة السجل (الخادم: 1–200، الافتراضي 30)
const int historyPageSize = 30;

final class ApiVolatilityRepository implements VolatilityRepository {
  ApiVolatilityRepository(this._client);

  final ApiClient _client;

  static const String todayPath = '/ai/volatility/today';
  static const String historyPath = '/ai/volatility';

  static Never _unreadable() =>
      throw const ApiException(ApiErrorKind.server, message: 'Volatility response not readable');

  @override
  Future<VolatilityToday> today(String instrumentId) => _client.get<VolatilityToday>(
        todayPath,
        query: {'instrument_id': instrumentId},
        decode: (raw) => VolatilityToday.fromJson(Json.from(raw)) ?? _unreadable(),
      );

  @override
  Future<ApiPage<VolatilityDay>> history(String instrumentId, {int offset = 0, int limit = historyPageSize}) =>
      _client.get<ApiPage<VolatilityDay>>(
        historyPath,
        query: {'instrument_id': instrumentId, 'limit': limit, 'offset': offset},
        decode: (raw) => ApiPage.fromJson<VolatilityDay>(raw, VolatilityDay.fromJson) ?? _unreadable(),
      );
}

/// قيمة اليوم ثابتة لآخر يوم التداول بنيويورك: منحفظ آخر جواب `ok` لكل أداة
/// (بالذاكرة وعالهاتف)، ومنرجّعه بلا طلب طالما يوم التداول ما تغيّر. بلا اتصال،
/// أو الخادم ما بيرد (شبكة / مهلة / 5xx / 429): نفس النسخة لنفس اليوم بس.
/// pending ولا مرة بينحفظ (لازم نسأل من جديد). السجل ما بيتخزّن.
final class CachingVolatilityRepository implements VolatilityRepository {
  CachingVolatilityRepository({
    required this.source,
    required this.prefs,
    required this.isOffline,
    DateTime Function()? clock,
  }) : _clock = clock ?? DateTime.now;

  final VolatilityRepository source;
  final SharedPreferences prefs;
  final bool Function() isOffline;
  final DateTime Function() _clock;

  final Map<String, VolatilityReady> _memory = {};

  static String storageKey(String instrumentId) => 'volatility_today:$instrumentId';

  static bool _servedFromCache(Object error) =>
      error is ApiException &&
      (error.isOffline ||
          error.kind == ApiErrorKind.server ||
          error.kind == ApiErrorKind.rateLimited ||
          error.kind == ApiErrorKind.unknown);

  /// المحفوظ لهالأداة، بس إذا عن يوم التداول الحالي
  VolatilityReady? _saved(String instrumentId) {
    final today = newYorkTradingDay(_clock().toUtc());
    final memory = _memory[instrumentId];
    if (memory != null) return memory.day == today ? memory : null;
    try {
      final raw = prefs.getString(storageKey(instrumentId));
      if (raw == null) return null;
      final json = Json.from(jsonDecode(raw));
      final day = VolatilityDay.fromJson(json?.object('value'));
      final savedAt = json?.dateTime('saved_at');
      if (day == null || day.day != today) return null;
      return _memory[instrumentId] = VolatilityReady(day, savedAt: savedAt);
    } on FormatException {
      return null;
    }
  }

  void _save(String instrumentId, VolatilityReady ready) {
    final at = _clock().toUtc();
    _memory[instrumentId] = VolatilityReady(ready.value, savedAt: at);
    // الكتابة عالهاتف بالخلفية؛ أي خطأ بينبلع (الكاش ما بيوقّف شاشة)
    prefs
        .setString(storageKey(instrumentId), jsonEncode({'saved_at': at.toIso8601String(), 'value': ready.value.toJson()}))
        .ignore();
  }

  @override
  Future<VolatilityToday> today(String instrumentId) async {
    // نفس اليوم: القيمة ثابتة، ما في داعي نسأل
    final saved = _saved(instrumentId);
    if (saved != null && !isOffline()) return VolatilityReady(saved.value);
    if (saved != null) return saved;
    if (isOffline()) throw const NoSavedDataException();
    final answer = await source.today(instrumentId);
    if (answer is VolatilityReady) _save(instrumentId, answer);
    return answer;
  }

  /// السحب للتحديث: اسأل الخادم حتى لو في نسخة لليوم (فشل الشبكة = النسخة)
  Future<VolatilityToday> refreshToday(String instrumentId) async {
    try {
      final answer = await source.today(instrumentId);
      if (answer is VolatilityReady) _save(instrumentId, answer);
      return answer;
    } catch (error) {
      final saved = _saved(instrumentId);
      if (saved == null || !_servedFromCache(error)) rethrow;
      return saved;
    }
  }

  @override
  Future<ApiPage<VolatilityDay>> history(String instrumentId, {int offset = 0, int limit = historyPageSize}) =>
      source.history(instrumentId, offset: offset, limit: limit);
}

/// المصدر: الخادم دايمًا
final volatilitySourceRepositoryProvider =
    Provider<VolatilityRepository>((ref) => ApiVolatilityRepository(ref.watch(apiClientProvider)));

/// ساعة الميزة (الاختبارات: وقت ثابت)
final volatilityClockProvider = Provider<DateTime Function()>((ref) => DateTime.now);

/// يلي بتقرأه الشاشات: المصدر وفوقه كاش اليوم (طول عمر التطبيق)
final volatilityRepositoryProvider = Provider<VolatilityRepository>((ref) => CachingVolatilityRepository(
      source: ref.watch(volatilitySourceRepositoryProvider),
      prefs: ref.watch(sharedPreferencesProvider),
      isOffline: () => ref.read(networkStatusProvider) == NetworkStatus.offline,
      clock: ref.watch(volatilityClockProvider),
    ));
