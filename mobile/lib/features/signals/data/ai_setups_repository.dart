import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/network/api_time.dart';
import '../../../core/network/realtime_client.dart';
import '../../../core/widgets/direction_badge.dart';
import 'prediction_read.dart';
import '../models/ai_setup.dart';
import '../models/ai_setup_stats.dart';

// ═══════════════════════════════════════════════════════════
// R7a: AiSetupsRepository - AI setups حقيقية (الأدوات الحقيقية بس، الذهب اليوم)
// ═══════════════════════════════════════════════════════════
//
// العقد (VERIFIED: docs/api/openapi.json، docs/notifications.md "AI setup alerts"،
// docs/predictions.md، docs/ai-contract.md، docs/api/asyncapi.yaml):
// - التاريخ: `GET /predictions?source=ai&instrument_id=&limit=&offset=` → `{items, total}`
//   (الأحدث أول؛ limit ≤ 200). الـ id = `ai:<setup_id>` → الربط مع الـ setup مباشر.
// - الأداء: `GET /predictions/stats?source=ai&instrument_id=&from=` (نفس فلاتر القائمة)
//   → `PredictionStats` (كل النتائج المحلولة، مش بس الصفحة المحمّلة).
// - setup واحد: `GET /predictions/ai:<setup_id>` → + `ai {state, entry, sl, tp, grade,
//   ev_r, valid_until, ...}` (404 = مش موجود / مش إلك).
// - الحالي: إشعارات `GET /me/notifications?type=ai_setup` (الأحدث لكل setup_id)، و
//   الحي على topic `ai_setups` (`{"op":"subscribe","topic":"ai_setups","instrument_id"}`،
//   frame `{"type":"ai_setup","setup":{...},"transition":{setup_id, from, to, at, reason, realized_r}}`
//   على `ai:setups:<instrument_id>`).
// - المتابعة: `GET /me/ai/follows` (قائمة)، `PUT` / `DELETE /me/ai/follows/{instrument_id}/intraday`
//   (PUT idempotent بلا جسم؛ DELETE 404 = أصلًا مش متابَع).
// - `GET /ai/setups/{id}/size` (404 / 409 بلا أسعار / 422 ملف المخاطرة / 502 / 503)،
//   `GET /ai/setups/{id}/explanation?lang=ar|en` (`explanation` null + `unavailable`).
//
// ولا شي محاكى هون أبدًا: بلا خادم (`aiSetups` مطفي) ما في AI setups بالتطبيق.

/// الـ profile الوحيد اليوم (gold 15m)
const String kAiSetupProfile = 'intraday';

/// صفحة من التاريخ (`/predictions` ما بيرجّع limit / offset: محسوبين هون)
@immutable
final class AiSetupHistoryPage {
  const AiSetupHistoryPage({required this.items, required this.total, required this.nextOffset});

  final List<AiSetup> items;
  final int total;

  /// offset الصفحة الجاية (بيحسب حتى العناصر يلي انرمت)
  final int nextOffset;

  bool get hasMore => nextOffset < total;
}

/// حدث حي على topic الـ setups
sealed class AiSetupLiveEvent {
  const AiSetupLiveEvent();
}

/// تغيير حالة setup
final class AiSetupLiveUpdate extends AiSetupLiveEvent {
  const AiSetupLiveUpdate(this.setup);

  final AiSetup setup;
}

/// رجع الاتصال بعد انقطاع: يلي فات بيتجاب بالـ REST مرة وحدة
final class AiSetupLiveResync extends AiSetupLiveEvent {
  const AiSetupLiveResync();
}

abstract interface class AiSetupsRepository {
  /// setups سابقة لأداة (الأحدث أول)
  Future<AiSetupHistoryPage> history({required String instrumentId, int offset = 0, int limit = 20});

  /// إحصاءات الخادم لنفس setups التاريخ ([from] = بداية الفترة، null = كل التاريخ)
  Future<AiSetupStats> stats({required String instrumentId, DateTime? from});

  /// آخر حالة لكل setup من إشعارات `ai_setup` (الأحدث أول)
  Future<List<AiSetup>> fromNotifications({int limit = 50});

  /// setup واحد من `/predictions/ai:<id>` (null = 404)
  Future<AiSetup?> prediction(String setupId);

  /// الأدوات المتابَعة (profile [kAiSetupProfile])
  Future<Set<String>> follows();

  Future<void> follow(String instrumentId);

  Future<void> unfollow(String instrumentId);

  Future<AiSetupSize> size(String setupId);

  /// الشرح بـ [language] (ar / en)؛ null = "غير متاح"
  Future<String?> explanation(String setupId, {required String language});

  /// الأحداث الحية لأداة (ما في WebSocket = ولا حدث)
  Stream<AiSetupLiveEvent> live(String instrumentId);
}

final class ApiAiSetupsRepository implements AiSetupsRepository {
  ApiAiSetupsRepository(this._client, {RealtimeClient? realtime}) : _realtime = realtime;

  final ApiClient _client;
  final RealtimeClient? _realtime;

  /// المعرّفات فيها `:` (`xauusd-intraday-buy:1h:...`) → مرمّزة بالمسار
  static String _segment(String id) => Uri.encodeComponent(id);

  @override
  Future<AiSetupHistoryPage> history({required String instrumentId, int offset = 0, int limit = 20}) =>
      _client.get<AiSetupHistoryPage>(
        '/predictions',
        query: {'source': 'ai', 'instrument_id': instrumentId, 'limit': limit, 'offset': offset},
        decode: (raw) {
          final json = Json.from(raw);
          final list = json?.raw['items'];
          if (json == null || list is! List) {
            throw const ApiException(ApiErrorKind.server, message: 'Predictions response not readable');
          }
          final items = mapValid(json.objects('items'), aiSetupFromPrediction);
          return AiSetupHistoryPage(
            items: items,
            total: json.integer('total') ?? offset + list.length,
            nextOffset: offset + list.length,
          );
        },
      );

  @override
  Future<AiSetupStats> stats({required String instrumentId, DateTime? from}) => _client.get<AiSetupStats>(
        '/predictions/stats',
        query: {'source': 'ai', 'instrument_id': instrumentId, if (from != null) 'from': toIsoUtc(from)},
        decode: (raw) {
          final json = Json.from(raw);
          final stats = json == null ? null : AiSetupStats.fromJson(json);
          if (stats == null) {
            throw const ApiException(ApiErrorKind.server, message: 'Prediction stats response not readable');
          }
          return stats;
        },
      );

  @override
  Future<List<AiSetup>> fromNotifications({int limit = 50}) => _client.get<List<AiSetup>>(
        '/me/notifications',
        query: {'type': 'ai_setup', 'limit': limit},
        decode: (raw) {
          final json = Json.from(raw);
          final List<Json>? items = json != null && json.raw['items'] is List
              ? json.objects('items')
              : raw is List
                  ? Json({'items': raw}).objects('items')
                  : null;
          if (items == null) throw const ApiException(ApiErrorKind.server, message: 'Notifications not readable');
          return latestPerSetup(mapValid(items, aiSetupFromNotification));
        },
      );

  @override
  Future<AiSetup?> prediction(String setupId) async {
    try {
      return await _client.get<AiSetup?>(
        '/predictions/${_segment('ai:$setupId')}',
        decode: (raw) => Json.from(raw) == null ? null : aiSetupFromPredictionDetail(Json.from(raw)!),
      );
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.notFound) return null;
      rethrow;
    }
  }

  @override
  Future<Set<String>> follows() => _client.get<Set<String>>(
        '/me/ai/follows',
        decode: (raw) {
          final list = raw is List ? raw : Json.from(raw)?.raw['items'];
          if (list is! List) throw const ApiException(ApiErrorKind.server, message: 'Follows not readable');
          return {
            for (final e in list)
              if (Json.from(e) case final f?)
                if ((f.string('profile') ?? kAiSetupProfile) == kAiSetupProfile)
                  if (f.string('instrument_id') case final id? when id.isNotEmpty) id,
          };
        },
      );

  @override
  Future<void> follow(String instrumentId) => _client.put<void>(
        '/me/ai/follows/${_segment(instrumentId)}/$kAiSetupProfile',
        decode: (_) {},
      );

  @override
  Future<void> unfollow(String instrumentId) async {
    try {
      await _client.delete<void>('/me/ai/follows/${_segment(instrumentId)}/$kAiSetupProfile', decode: (_) {});
    } on ApiException catch (e) {
      // 404 = أصلًا مش متابَع: النتيجة نفسها
      if (e.kind != ApiErrorKind.notFound) rethrow;
    }
  }

  @override
  Future<AiSetupSize> size(String setupId) => _client.get<AiSetupSize>(
        '/ai/setups/${_segment(setupId)}/size',
        decode: (raw) =>
            aiSetupSizeFromJson(Json.from(raw)) ??
            (throw const ApiException(ApiErrorKind.server, message: 'Size response not readable')),
      );

  @override
  Future<String?> explanation(String setupId, {required String language}) => _client.get<String?>(
        '/ai/setups/${_segment(setupId)}/explanation',
        query: {'lang': language == 'ar' ? 'ar' : 'en'},
        decode: (raw) {
          final json = Json.from(raw);
          if (json == null || json.string('explanation_status') == 'unavailable') return null;
          final text = json.string('explanation')?.trim();
          return text == null || text.isEmpty ? null : text;
        },
      );

  @override
  Stream<AiSetupLiveEvent> live(String instrumentId) {
    final client = _realtime;
    if (client == null) return const Stream.empty();
    return client.topic(RealtimeTopic.aiSetups(instrumentId)).transform(
          StreamTransformer.fromHandlers(handleData: (frame, sink) {
            if (frame['type'] == kRealtimeResubscribed) {
              sink.add(const AiSetupLiveResync());
              return;
            }
            if (aiSetupFromFrame(frame, instrumentId: instrumentId) case final setup?) {
              sink.add(AiSetupLiveUpdate(setup));
            }
          }),
        );
  }
}

/// AI setups حقيقية دايمًا (G1: ما عاد في USE_REAL_API؛ ولا محاكاة أبدًا)
final aiSetupsRepositoryProvider = Provider<AiSetupsRepository>(
  (ref) => ApiAiSetupsRepository(ref.watch(apiClientProvider), realtime: ref.watch(realtimeClientProvider)),
);

// ── التحويل (ولا دالة بترمي: عنصر ما بينقرا = null وبينتشال) ─────────────

/// buy / sell (أو long / short) → الاتجاه؛ غير هيك null (العنصر بينرمى)
SignalDirection? aiDirection(String? raw) => switch (raw?.trim().toLowerCase()) {
      'buy' || 'long' => SignalDirection.long,
      'sell' || 'short' => SignalDirection.short,
      _ => null,
    };

/// `reason`: نص واحد = سبب واحد، قائمة = بالترتيب؛ الفاضي بينشال
List<String> aiReasons(Object? raw) {
  if (raw is String) return raw.trim().isEmpty ? const [] : [raw.trim()];
  if (raw is List) {
    return [
      for (final r in raw)
        if (r is String && r.trim().isNotEmpty) r.trim(),
    ];
  }
  return const [];
}

/// `ai:<setup_id>` → `<setup_id>`
String aiSetupIdOf(String predictionId) => predictionId.startsWith('ai:') ? predictionId.substring(3) : predictionId;

String? _nonEmpty(String? s) => s == null || s.trim().isEmpty ? null : s.trim();

/// `PredictionRead` بـ source=ai → setup سابق (نفس قارئ main: [RuleBasedSetup])
AiSetup? aiSetupFromPrediction(Json json) {
  final base = RuleBasedSetup.fromJson(json);
  if (base == null) return null;
  if (base.source != null && base.source != 'ai') return null;
  final direction = aiDirection(base.direction);
  final setupId = _nonEmpty(aiSetupIdOf(base.id));
  if (direction == null || setupId == null) return null;
  final outcome = AiSetupOutcome.fromApi(base.outcome);
  return AiSetup(
    setupId: setupId,
    direction: direction,
    // الحالة من النتيجة (docs/predictions.md §2): open = ARMED / ACTIVE (مش معروف أيّا)
    state: switch (outcome) {
      AiSetupOutcome.tpHit || AiSetupOutcome.slHit => AiSetupState.closed,
      AiSetupOutcome.expired => AiSetupState.expired,
      _ => AiSetupState.unknown,
    },
    symbol: base.symbol,
    instrumentId: base.instrumentId,
    timeframe: base.timeframe,
    riskReward: base.riskReward,
    probability: base.probability,
    outcome: outcome,
    outcomeRaw: base.outcome,
    realizedR: base.realizedR,
    generatedAt: base.generatedAt,
    resolvedAt: base.resolvedAt,
    updatedAt: base.resolvedAt ?? base.generatedAt,
  );
}

/// `PredictionDetail` (+ `ai`: الحالة والأسعار)
AiSetup? aiSetupFromPredictionDetail(Json json) {
  final base = aiSetupFromPrediction(json);
  if (base == null) return null;
  final ai = json.object('ai');
  if (ai == null) return base;
  final stateRaw = ai.string('state');
  final state = AiSetupState.fromApi(stateRaw);
  return AiSetup(
    setupId: base.setupId,
    direction: base.direction,
    state: state == AiSetupState.unknown && stateRaw == null ? base.state : state,
    stateRaw: stateRaw,
    symbol: base.symbol,
    instrumentId: base.instrumentId,
    timeframe: base.timeframe,
    entry: ai.number('entry'),
    sl: ai.number('sl'),
    tp: ai.number('tp'),
    riskReward: base.riskReward,
    probability: base.probability,
    grade: _nonEmpty(ai.string('grade')),
    validUntil: ai.dateTime('valid_until'),
    outcome: base.outcome,
    outcomeRaw: base.outcomeRaw,
    realizedR: base.realizedR,
    generatedAt: base.generatedAt,
    resolvedAt: base.resolvedAt,
    updatedAt: base.updatedAt,
  );
}

/// `data.size` (إشعار ARMED) أو `AISizeRead`. `{error}` أو ناقص = null
AiSetupSize? aiSetupSizeFromJson(Json? json) {
  if (json == null || json.raw.containsKey('error')) return null;
  final lots = json.number('lots');
  final risk = json.number('risk_amount');
  if (lots == null || risk == null) return null;
  return AiSetupSize(
    lots: lots,
    riskAmount: risk,
    currency: _nonEmpty(json.string('currency') ?? json.object('inputs')?.string('currency')),
    marginRequired: json.number('margin_required'),
    feasible: json.boolean('feasible') ?? true,
    warnings: aiReasons(json.raw['warnings']),
    source: json.string('source'),
    balance: json.object('inputs')?.number('balance'),
    riskPerTradePct: json.object('inputs')?.number('risk_per_trade_pct'),
    taken: json.boolean('taken'),
  );
}

/// `data` تبع إشعار `ai_setup` (docs/notifications.md "Content")
AiSetup? aiSetupFromNotificationData(Json data, {DateTime? createdAt}) {
  final setupId = _nonEmpty(data.string('setup_id'));
  final direction = aiDirection(data.string('direction'));
  if (setupId == null || direction == null) return null;
  final transition = data.object('transition');
  final stateRaw = data.string('state') ?? transition?.string('to');
  final instrument = data.object('instrument');
  return AiSetup(
    setupId: setupId,
    direction: direction,
    state: AiSetupState.fromApi(stateRaw),
    stateRaw: stateRaw,
    symbol: _nonEmpty(instrument?.string('symbol') ?? data.string('symbol')),
    instrumentId: _nonEmpty(instrument?.string('id') ?? data.string('instrument_id')),
    entry: data.number('entry'),
    sl: data.number('new_sl') ?? data.number('sl'),
    tp: data.number('tp'),
    riskReward: data.number('r_multiple'),
    probability: data.number('probability'),
    grade: _nonEmpty(data.string('grade')),
    validUntil: data.dateTime('valid_until'),
    reasons: aiReasons(data.raw['reason']),
    late: data.boolean('late') ?? false,
    explanation: data.string('explanation_status') == 'unavailable' ? null : _nonEmpty(data.string('explanation')),
    size: aiSetupSizeFromJson(data.object('size')),
    realizedR: data.number('realized_r') ?? transition?.number('realized_r'),
    updatedAt: transition?.dateTime('at') ?? createdAt,
  );
}

/// `NotificationRead` من نوع `ai_setup` (غير هيك null)
AiSetup? aiSetupFromNotification(Json json) {
  if (json.string('type') != 'ai_setup') return null;
  final data = json.object('data');
  if (data == null) return null;
  return aiSetupFromNotificationData(data, createdAt: json.dateTime('created_at'));
}

/// frame حي `ai_setup` (asyncapi AISetup): `setup` كما رجّعه ai-service + `transition`
AiSetup? aiSetupFromFrame(Map<String, Object?> frame, {String? instrumentId}) {
  if (frame['type'] != 'ai_setup') return null;
  final setup = Json.from(frame['setup']);
  final transition = Json.from(frame['transition']);
  if (setup == null) return null;
  final setupId = _nonEmpty(setup.string('setup_id') ?? transition?.string('setup_id'));
  final direction = aiDirection(setup.string('direction'));
  if (setupId == null || direction == null) return null;
  final stateRaw = transition?.string('to') ?? setup.string('state');
  return AiSetup(
    setupId: setupId,
    direction: direction,
    state: AiSetupState.fromApi(stateRaw),
    stateRaw: stateRaw,
    instrumentId: instrumentId,
    entry: setup.number('entry'),
    sl: transition?.number('sl') ?? setup.number('sl'),
    tp: setup.number('tp'),
    riskReward: setup.number('r_multiple'),
    probability: setup.number('probability'),
    grade: _nonEmpty(setup.string('grade')),
    validUntil: setup.dateTime('valid_until'),
    // نفس `data.reason` بالإشعار (سبب الانتقال)
    reasons: aiReasons(transition?.raw['reason'] ?? setup.raw['reason']),
    realizedR: transition?.number('realized_r'),
    updatedAt: transition?.dateTime('at'),
  );
}

/// الأحدث لكل setup_id (القائمة جاية الأحدث أول؛ الأقدم بيكمّل الناقص)
List<AiSetup> latestPerSetup(List<AiSetup> newestFirst) {
  final byId = <String, AiSetup>{};
  for (final s in newestFirst.reversed) {
    final existing = byId[s.setupId];
    byId[s.setupId] = existing == null ? s : existing.mergedWith(s);
  }
  final list = byId.values.toList()
    ..sort((a, b) => (b.updatedAt ?? DateTime(0)).compareTo(a.updatedAt ?? DateTime(0)));
  return list;
}
