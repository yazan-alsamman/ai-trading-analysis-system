import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/strategy_signals_models.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-07: التفعيلات + الإشارات الحية + خطط الصفقات
// ═══════════════════════════════════════════════════════════
//
// العقد (VERIFIED من الكود، مش من الذاكرة):
// - `GET /me/strategies` → قائمة `UserStrategyRead` (الأقدم أول).
// - `POST /me/strategies` `{strategy_key, instrument_id, timeframe, params, name?,
//   is_active, notify, risk_override?}` → 201. 409 = نفس الإعداد مفعّل (نص بلا رمز)،
//   400 = الحد (20)، 422 = أداة مش فعّالة / استراتيجية مخصّصة ما بتشتغل.
// - `PATCH /me/strategies/{id}` (الحقول الموجودة بس؛ `is_active` / `notify` /
//   `params` ما بيقبلوا null). 404 = مش إلك / انحذف.
// - `DELETE /me/strategies/{id}` → 204.
// - `GET /signals?mine=true&limit&offset` → `Page[SignalRead]` (الأحدث أول، ≤ 100).
//   (الـ prompt ما ذكر `mine`: بلاه بيرجّع كل الإشارات يلي بيحق للمستخدم يشوفها.)
// - `GET /me/signal-plans?limit&offset` → `Page[SignalPlanRead]` (الأحدث أول، ≤ 100).
// ولا log للعناوين أو التوكن.

abstract interface class StrategySignalsRepository {
  Future<List<StrategyActivation>> activations();

  Future<StrategyActivation> activate(ActivationDraft draft);

  /// [name]: نص فاضي = يمسح الاسم (null بالجسم). الحقول null ما بتنبعت.
  Future<StrategyActivation> update(String id, {String? name, bool? isActive, bool? notify});

  Future<void> deactivateForever(String id);

  /// إشارات تفعيلاتي الفعّالة (`mine=true`)
  Future<LivePage<LiveSignal>> signals({int offset = 0, int limit = kLiveSignalsPage});

  Future<LivePage<SignalPlan>> plans({int offset = 0, int limit = kSignalPlansPage});
}

/// كم إشارة بالصفحة
const int kLiveSignalsPage = 20;

/// كم خطة بالطلب (أقصى الخادم)
const int kSignalPlansPage = 100;

final class ApiStrategySignalsRepository implements StrategySignalsRepository {
  ApiStrategySignalsRepository(this._client);

  final ApiClient _client;

  static const String _base = '/me/strategies';

  static String _path(String id) => '$_base/${Uri.encodeComponent(id)}';

  static StrategyActivation _one(Object? raw) => switch (Json.from(raw)) {
        final json? => activationFromJson(json),
        null => null,
      } ??
      (throw const ApiException(ApiErrorKind.server, message: 'Activation not readable'));

  @override
  Future<List<StrategyActivation>> activations() => _client.get(
        _base,
        decode: (raw) {
          if (raw is! List) throw const ApiException(ApiErrorKind.server, message: 'Activations not readable');
          return mapValid([for (final item in raw) if (Json.from(item) case final j?) j], activationFromJson);
        },
      );

  @override
  Future<StrategyActivation> activate(ActivationDraft draft) => _client.post(_base, body: draft.toJson(), decode: _one);

  @override
  Future<StrategyActivation> update(String id, {String? name, bool? isActive, bool? notify}) => _client.patch(
        _path(id),
        body: {
          if (name != null) 'name': name.trim().isEmpty ? null : name.trim(),
          if (isActive != null) 'is_active': isActive,
          if (notify != null) 'notify': notify,
        },
        decode: _one,
      );

  @override
  Future<void> deactivateForever(String id) => _client.delete(_path(id), decode: (_) {});

  @override
  Future<LivePage<LiveSignal>> signals({int offset = 0, int limit = kLiveSignalsPage}) => _client.get(
        '/signals',
        query: {'mine': true, 'limit': limit, 'offset': offset},
        decode: (raw) => _page(raw, offset, liveSignalFromJson, 'Signals not readable'),
      );

  @override
  Future<LivePage<SignalPlan>> plans({int offset = 0, int limit = kSignalPlansPage}) => _client.get(
        '/me/signal-plans',
        query: {'limit': limit, 'offset': offset},
        decode: (raw) => _page(raw, offset, signalPlanFromJson, 'Plans not readable'),
      );

  static LivePage<T> _page<T extends Object>(Object? raw, int offset, T? Function(Json) item, String what) {
    final json = Json.from(raw);
    final list = json?.raw['items'];
    if (json == null || list is! List) throw ApiException(ApiErrorKind.server, message: what);
    return LivePage<T>(
      items: mapValid(json.objects('items'), item),
      total: json.integer('total') ?? offset + list.length,
      nextOffset: offset + list.length,
    );
  }
}

final strategySignalsRepositoryProvider = Provider<StrategySignalsRepository>(
  (ref) => ApiStrategySignalsRepository(ref.watch(apiClientProvider)),
);

// ── التحويل (ولا دالة بترمي: عنصر ما بينقرا = null وبينتشال) ─────────────

String? _text(Json json, String key) {
  final v = json.string(key)?.trim();
  return v == null || v.isEmpty ? null : v;
}

Map<String, Object?>? _map(Json json, String key) => json.object(key)?.raw;

/// `UserStrategyRead` (null = ناقص معرّف / مفتاح / أداة / إطار / وقت)
StrategyActivation? activationFromJson(Json json) {
  final id = _text(json, 'id');
  final key = _text(json, 'strategy_key');
  final instrument = _text(json, 'instrument_id');
  final timeframe = _text(json, 'timeframe');
  final created = json.dateTime('created_at');
  if (id == null || key == null || instrument == null || timeframe == null || created == null) return null;
  return StrategyActivation(
    id: id,
    strategyKey: key,
    params: _map(json, 'params') ?? const {},
    instrumentId: instrument,
    timeframeRaw: timeframe,
    name: _text(json, 'name'),
    isActive: json.boolean('is_active') ?? true,
    notify: json.boolean('notify') ?? true,
    riskOverride: _map(json, 'risk_override'),
    createdAt: created,
  );
}

/// `SignalRead` (null = ناقص معرّف / وقت / اتجاه / سعر)
LiveSignal? liveSignalFromJson(Json json) {
  final id = _text(json, 'id');
  final instrument = _text(json, 'instrument_id');
  final timeframe = _text(json, 'timeframe');
  final key = _text(json, 'strategy_key');
  final bar = json.dateTime('bar_time') ?? json.dateTime('time');
  final side = LiveSignalSide.fromApi(json.string('side'));
  final price = json.number('price');
  if (id == null || instrument == null || timeframe == null || key == null || bar == null || side == null || price == null) {
    return null;
  }
  return LiveSignal(
    id: id,
    instrumentId: instrument,
    timeframeRaw: timeframe,
    strategyKey: key,
    barTime: bar,
    side: side,
    price: price,
    strength: json.number('strength'),
    reason: _text(json, 'reason'),
  );
}

/// `plan` (docs/risk-management.md "Trade plans"): كل حقل اختياري
TradePlan tradePlanFromJson(Json json) => TradePlan(
      entryRef: json.number('entry_ref'),
      stop: json.number('stop'),
      targets: [
        for (final t in json.objects('targets'))
          if (t.number('price') case final price?) PlanTarget(price: price, r: t.number('r'), closePct: t.number('close_pct')),
      ],
      quantity: json.number('quantity'),
      lots: json.number('lots'),
      lotsFeasible: json.boolean('lots_feasible'),
      riskAmount: json.number('risk_amount'),
      riskPct: json.number('risk_pct'),
      rr: json.number('rr'),
      invalidReason: _text(json, 'invalid_reason'),
      currency: _text(json, 'quote_currency'),
      accountSize: json.number('account_size'),
    );

/// `SignalPlanRead` (null = بلا معرّف / إشارة مقروءة / خطة)
SignalPlan? signalPlanFromJson(Json json) {
  final id = _text(json, 'id');
  final signalJson = json.object('signal');
  final signal = signalJson == null ? null : liveSignalFromJson(signalJson);
  final plan = json.object('plan');
  if (id == null || signal == null || plan == null) return null;
  return SignalPlan(id: id, userStrategyId: _text(json, 'user_strategy_id'), signal: signal, plan: tradePlanFromJson(plan));
}
