import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_page.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/widgets/direction_badge.dart';
import '../models/expert_signal.dart';

// ═══════════════════════════════════════════════════════════
// إشارات الخبير (R6c، D7 3): `GET /experts/{id}/signals?limit&offset`
// ═══════════════════════════════════════════════════════════
//
// docs/subscriptions.md §6: إشارات استراتيجيات الخبير العامة (الأحدث أول) مع خطته
// لما محسوبة: `{id, instrument {id, symbol}, timeframe, strategy_key, strategy_name,
// side, strength, price, reason, bar_time, plan}`؛ `limit` 1–100. بس للمشتركين بميزة
// `signals_feed` + الخبير نفسه + الأدمن؛ غيرهم 403. ما بتنحفظ offline.

/// 403: الإشارات للمشتركين بس (نفس الحالة المقفولة بالشاشة)
final class ExpertSignalsLockedException implements Exception {
  const ExpertSignalsLockedException();
}

abstract interface class ExpertSignalsRepository {
  Future<ApiPage<ExpertSignal>> page(String expertId, {required int offset});
}

double? _positive(Json json, String key) {
  final v = json.number(key);
  return v == null || v <= 0 ? null : v;
}

/// `plan` → domain (null = ما في خطة أو فاضية)
ExpertSignalPlan? expertSignalPlanFromJson(Json? json) {
  if (json == null) return null;
  final plan = ExpertSignalPlan(
    entry: _positive(json, 'entry_ref') ?? _positive(json, 'entry'),
    stop: _positive(json, 'stop'),
    targets: mapValid(json.objects('targets'), (t) {
      final price = _positive(t, 'price');
      if (price == null) return null;
      final close = t.number('close_pct');
      return ExpertSignalTarget(
        price: price,
        r: t.number('r'),
        closePct: close == null || close < 0 || close > 100 ? null : close,
      );
    }),
    riskAmount: _positive(json, 'risk_amount'),
    riskPct: _positive(json, 'risk_pct'),
  );
  return plan.isEmpty ? null : plan;
}

/// عنصر من الصفحة → domain (null لو ناقص: id، رمز، اتجاه، سعر، وقت)
ExpertSignal? expertSignalFromJson(Json json) {
  final id = json.string('id')?.trim();
  final symbol = json.object('instrument')?.string('symbol')?.trim().toUpperCase();
  final direction = switch (json.string('side')?.trim().toLowerCase()) {
    'buy' || 'long' => SignalDirection.long,
    'sell' || 'short' => SignalDirection.short,
    _ => null,
  };
  final price = _positive(json, 'price');
  final time = json.dateTime('bar_time');
  if (id == null || id.isEmpty || symbol == null || symbol.isEmpty || symbol == '?' || direction == null) {
    return null;
  }
  if (price == null || time == null) return null;
  final name = json.string('strategy_name')?.trim();
  return ExpertSignal(
    id: id,
    symbol: symbol,
    direction: direction,
    price: price,
    time: time,
    timeframe: json.string('timeframe')?.trim(),
    strategyName: name == null || name.isEmpty ? null : name,
    strength: ExpertSignalStrength.fromValue(json.number('strength')),
    reason: json.string('reason')?.trim() ?? '',
    plan: expertSignalPlanFromJson(json.object('plan')),
  );
}

final class ApiExpertSignalsRepository implements ExpertSignalsRepository {
  ApiExpertSignalsRepository(this._client, {this.pageSize = 20});

  final ApiClient _client;

  /// الخادم: 1–100
  final int pageSize;

  @override
  Future<ApiPage<ExpertSignal>> page(String expertId, {required int offset}) async {
    try {
      return await _client.get<ApiPage<ExpertSignal>>(
        '/experts/${Uri.encodeComponent(expertId)}/signals',
        query: {'limit': pageSize.clamp(1, 100), 'offset': offset < 0 ? 0 : offset},
        decode: (raw) =>
            ApiPage.fromJson(raw, expertSignalFromJson) ??
            (throw const ApiException(ApiErrorKind.server, message: 'Expert signals not readable')),
      );
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.forbidden) throw const ExpertSignalsLockedException();
      rethrow;
    }
  }
}

/// حساب تاني = مستودع جديد
final expertSignalsRepositoryProvider = Provider<ExpertSignalsRepository>((ref) {
  ref.watch(cacheOwnerProvider);
  return ApiExpertSignalsRepository(ref.watch(apiClientProvider));
});
