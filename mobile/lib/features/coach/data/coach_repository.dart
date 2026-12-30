import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../markets/models/market_models.dart';
import 'coach_models.dart';

// `/me/sim` (docs/coach-simulator.md). دايمًا الخادم: ما في محاكاة محليّة، والميزة
// مقفولة بـ SIM_COACH_ENABLED عالخادم (مقفولة = 503 `not_configured` من
// `GET /me/sim/scenarios`، backend `service.require_enabled`؛ خادم قديم = 404).
// ما في حقل لغة بأي طلب (العقد ما فيه): العناوين EN + AR جاية سوا، والتقرير عربي.
// تدريب بس: حساب افتراضي على بيانات تاريخية، ولا مرة مال حقيقي.

/// إنهاء الجلسة بيستنى تقرير الـ AI (النموذج، Gemini، القالب): لحد ~45 ث
const kCoachFinishTimeout = Duration(seconds: 60);

abstract interface class CoachRepository {
  Future<List<CoachScenario>> scenarios();
  Future<List<CoachSessionSummary>> sessions();
  Future<CoachSession> start(String scenarioKey, String step);
  Future<CoachSession> get(String id);
  Future<List<Candle>> bars(String id, Timeframe timeframe);

  /// [steps] شمعة من إطار الخطوة، أو لحد 15 دقيقة قبل الخبر الجاي
  Future<CoachSession> advance(String id, {int steps = 1, bool toNextEvent = false});
  Future<CoachSession> placeOrder(String id, CoachOrderInput order);
  Future<CoachSession> cancelOrder(String id, int orderId);
  Future<CoachSession> updateLevels(String id, int positionId, {double? stopLoss, double? takeProfit});

  /// [lots] بيسكّر جزء من الصفقة بس (تأمين)، وبدونه بتتسكّر كلها
  Future<CoachSession> closePosition(String id, int positionId, {double? lots});
  Future<CoachSession> finish(String id);
  Future<CoachSession> abandon(String id);

  /// `POST /me/sim/sessions/{id}/report`: النموذج بيكتب التقرير من جديد (لما
  /// الأول طلع من القالب). بيرجّع الجلسة مع التقرير الجديد (ممكن يرجع قالب
  /// إذا النموذج ما ردّ). 409 `not_finished`، 429، 503.
  Future<CoachSession> regenerateReport(String id);
}

final class ApiCoachRepository implements CoachRepository {
  ApiCoachRepository(this._client);

  final ApiClient _client;

  static String _path(String id) => '/me/sim/sessions/${Uri.encodeComponent(id)}';

  static CoachSession _session(Object? raw) => CoachSession.fromJson(raw) ?? (throw const ApiException(ApiErrorKind.server, message: 'bad coach session'));

  static Options get _long => Options(receiveTimeout: kCoachFinishTimeout, sendTimeout: kCoachFinishTimeout);

  @override
  Future<List<CoachScenario>> scenarios() => _client.get(
        '/me/sim/scenarios',
        decode: (raw) => mapValid([
          for (final s in (raw is List ? raw : const []))
            if (Json.from(s) case final j?) j
        ], CoachScenario.fromJson),
      );

  @override
  Future<List<CoachSessionSummary>> sessions() => _client.get(
        '/me/sim/sessions',
        query: {'limit': 50},
        decode: (raw) => mapValid((Json.from(raw) ?? const Json({})).objects('items'), CoachSessionSummary.fromJson),
      );

  @override
  Future<CoachSession> start(String scenarioKey, String step) => _client.post('/me/sim/sessions', body: {'scenario_key': scenarioKey, 'step': step}, decode: _session);

  @override
  Future<CoachSession> get(String id) => _client.get(_path(id), decode: _session);

  @override
  Future<List<Candle>> bars(String id, Timeframe timeframe) => _client.get(
        '${_path(id)}/bars',
        query: {'timeframe': timeframe.apiValue},
        decode: (raw) => mapValid([
          for (final b in (raw is List ? raw : const []))
            if (Json.from(b) case final j?) j
        ], coachCandle),
      );

  @override
  Future<CoachSession> advance(String id, {int steps = 1, bool toNextEvent = false}) => _client.post(
        '${_path(id)}/advance',
        body: toNextEvent ? {'to': 'next_event'} : {'steps': steps},
        options: _long, // الوصول للنهاية بينهي الجلسة (تقرير)
        decode: (raw) => _session((Json.from(raw) ?? const Json({})).raw['session']),
      );

  @override
  Future<CoachSession> placeOrder(String id, CoachOrderInput order) => _client.post('${_path(id)}/orders', body: order.toJson(), decode: _session);

  @override
  Future<CoachSession> cancelOrder(String id, int orderId) => _client.delete('${_path(id)}/orders/$orderId', decode: _session);

  @override
  Future<CoachSession> updateLevels(String id, int positionId, {double? stopLoss, double? takeProfit}) => _client.patch(
        '${_path(id)}/positions/$positionId',
        body: {'stop_loss': stopLoss, 'take_profit': takeProfit},
        decode: _session,
      );

  @override
  Future<CoachSession> closePosition(String id, int positionId, {double? lots}) =>
      _client.post('${_path(id)}/positions/$positionId/close', body: lots == null ? null : {'lots': lots}, decode: _session);

  @override
  Future<CoachSession> finish(String id) => _client.post('${_path(id)}/finish', options: _long, decode: _session);

  @override
  Future<CoachSession> abandon(String id) => _client.post('${_path(id)}/abandon', decode: _session);

  /// نفس مهلة الإنهاء (النموذج بيكتب التقرير)
  @override
  Future<CoachSession> regenerateReport(String id) =>
      _client.post('${_path(id)}/report', options: _long, decode: _session);
}

final coachRepositoryProvider = Provider<CoachRepository>((ref) => ApiCoachRepository(ref.watch(apiClientProvider)));

final coachScenariosProvider = FutureProvider.autoDispose<List<CoachScenario>>((ref) => ref.watch(coachRepositoryProvider).scenarios());

final coachSessionsProvider = FutureProvider.autoDispose<List<CoachSessionSummary>>((ref) => ref.watch(coachRepositoryProvider).sessions());

/// كرت "Trading coach" بتبويب Signals (C1): بيطلع بس لما الخادم يقول الميزة شغّالة
/// (`GET /me/sim/scenarios` = 200). مطفية (503 `not_configured` / 404) أو مش
/// معروفة بعد خطأ = مخفي (قسم بلا دعم من الخادم بينخفى). ما إلو علاقة بـ aiSetups.
final coachAvailableProvider = FutureProvider.autoDispose<bool>((ref) async {
  try {
    await ref.watch(coachScenariosProvider.future);
    return true;
  } catch (_) {
    return false;
  }
});
