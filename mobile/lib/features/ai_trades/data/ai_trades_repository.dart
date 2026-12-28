import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../signals/data/ai_setups_repository.dart' show aiDirection, kAiSetupProfile;
import '../../signals/models/ai_setup.dart';
import '../models/ai_trade.dart';

// ═══════════════════════════════════════════════════════════
// B10: "I took this trade" + "AI trades I took"
// ═══════════════════════════════════════════════════════════
//
// العقد (VERIFIED: backend/app/api/v1/ai.py `take_setup` / `untake_setup` /
// `my_ai_trades`، backend/app/schemas/ai.py `TakeIn` / `TakeRead` / `AITradeRead`،
// docs/risk-management.md "AI setups (B10)"):
// - `POST /ai/setups/{id}/take` جسم اختياري `{lots?, entry_price?}` (extra=forbid:
//   منبعت الموجود بس). 201 أول مرة، 200 = نفس الأخد (ما بيتغيّر). 409 = مش ARMED / ACTIVE.
// - `DELETE /ai/setups/{id}/take` → 204؛ 409 بعد ما يخلص الـ setup؛ 404 = مش مأخود.
// - `GET /me/ai/trades?limit=&offset=` → `Page[AITradeRead]` (الأحدث أول، limit ≤ 100).
// 409 بيرجع `detail` نص (بلا `detail.code`): الشاشة بتعرض نصها هي.
// ولا شي محاكى هون: سجل شخصي بالخادم، ولا شي بيروح لوسيط.

abstract interface class AiTradesRepository {
  /// "I took this trade". [lots] null = الحجم المحفوظ بالخادم؛ [entryPrice] null = سعر الـ setup
  Future<AiTakeResult> take(String setupId, {double? lots, double? entryPrice});

  /// التراجع: true = انشال، false = أصلًا مش مأخود (404، النتيجة نفسها)
  Future<bool> untake(String setupId);

  /// صفقاتي من الـ AI (الأحدث أول)
  Future<AiTradesPage> trades({int offset = 0, int limit = 20});
}

final class ApiAiTradesRepository implements AiTradesRepository {
  ApiAiTradesRepository(this._client);

  final ApiClient _client;

  /// المعرّفات فيها `:` → مرمّزة بالمسار
  static String _segment(String id) => Uri.encodeComponent(id);

  @override
  Future<AiTakeResult> take(String setupId, {double? lots, double? entryPrice}) async {
    final body = <String, Object?>{
      if (lots != null) 'lots': lots,
      if (entryPrice != null) 'entry_price': entryPrice,
    };
    final result = await _client.postWithStatus<AiTake>(
      '/ai/setups/${_segment(setupId)}/take',
      body: body.isEmpty ? null : body,
      decode: (raw) =>
          aiTakeFromJson(Json.from(raw)) ??
          (throw const ApiException(ApiErrorKind.server, message: 'Take response not readable')),
    );
    return AiTakeResult(take: result.data, created: result.status == 201);
  }

  @override
  Future<bool> untake(String setupId) async {
    try {
      await _client.delete<void>('/ai/setups/${_segment(setupId)}/take', decode: (_) {});
      return true;
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.notFound) return false;
      rethrow;
    }
  }

  @override
  Future<AiTradesPage> trades({int offset = 0, int limit = 20}) => _client.get<AiTradesPage>(
        '/me/ai/trades',
        query: {'limit': limit, 'offset': offset},
        decode: (raw) {
          final json = Json.from(raw);
          final list = json?.raw['items'];
          if (json == null || list is! List) {
            throw const ApiException(ApiErrorKind.server, message: 'AI trades response not readable');
          }
          return AiTradesPage(
            items: mapValid(json.objects('items'), aiTradeFromJson),
            total: json.integer('total') ?? offset + list.length,
            nextOffset: offset + list.length,
          );
        },
      );
}

final aiTradesRepositoryProvider = Provider<AiTradesRepository>(
  (ref) => ApiAiTradesRepository(ref.watch(apiClientProvider)),
);

// ── التحويل (ولا دالة بترمي: عنصر ما بينقرا = null وبينتشال) ─────────────

String? _nonEmpty(String? s) => s == null || s.trim().isEmpty ? null : s.trim();

/// `TakeRead` (null = ناقص `setup_id` أو `taken_at`)
AiTake? aiTakeFromJson(Json? json) {
  if (json == null) return null;
  final setupId = _nonEmpty(json.string('setup_id'));
  final takenAt = json.dateTime('taken_at');
  if (setupId == null || takenAt == null) return null;
  return AiTake(
    setupId: setupId,
    takenAt: takenAt,
    lots: json.number('lots'),
    riskAmount: json.number('risk_amount'),
    entryPrice: json.number('entry_price'),
    closedAt: json.dateTime('closed_at'),
    realizedR: json.number('realized_r'),
    pnl: json.number('pnl'),
    closeReason: _nonEmpty(json.string('close_reason')),
  );
}

/// `AITradeRead` (null = الأخد ما بينقرا، أو بلا أداة / اتجاه)
AiTrade? aiTradeFromJson(Json json) {
  final take = aiTakeFromJson(json);
  final instrumentId = _nonEmpty(json.string('instrument_id'));
  final direction = aiDirection(json.string('direction'));
  if (take == null || instrumentId == null || direction == null) return null;
  final stateRaw = _nonEmpty(json.string('state'));
  return AiTrade(
    take: take,
    instrumentId: instrumentId,
    profile: _nonEmpty(json.string('profile')) ?? kAiSetupProfile,
    direction: direction,
    state: AiSetupState.fromApi(stateRaw),
    stateRaw: stateRaw,
    entry: json.number('entry'),
    sl: json.number('sl'),
    tp: json.number('tp'),
    exitReason: _nonEmpty(json.string('exit_reason')),
  );
}
