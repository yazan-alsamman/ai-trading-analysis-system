import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/coach/data/coach_models.dart';
import 'package:trading_app/features/coach/data/coach_repository.dart';
import 'package:trading_app/features/markets/models/market_models.dart';

// C1: خادم المدرّب بالذاكرة. الافتراضي بـ testScope = الميزة مطفية (503
// `not_configured`، متل `SIM_COACH_ENABLED=false`): كرت Signals مخفي ولا طلب شبكة.

/// الخطأ يلي بيرجّعه الخادم لما المدرّب مطفي (backend `service.require_enabled`)
const kCoachOffError = ApiException(ApiErrorKind.server, statusCode: 503, code: 'not_configured', message: 'the coach simulator is turned off');

/// جلسة حقيقية مسجّلة من الخادم (نفس fixture الويب)
Map<String, Object?> coachFixture() =>
    jsonDecode(File('test/features/coach/coach_session_finished.json').readAsStringSync()) as Map<String, Object?>;

/// سيناريو من الـ fixture مع تغييرات ([overrides] فوق JSON الخادم)
CoachScenario coachScenario(Map<String, Object?> overrides) =>
    CoachScenario.fromJson(Json({...coachFixture()['scenario']! as Map<String, Object?>, ...overrides}))!;

final class FakeCoachServer implements CoachRepository {
  FakeCoachServer({this.scenarioList, this.scenariosError, this.sessionList = const [], this.current});

  /// الميزة مطفية
  FakeCoachServer.off() : this(scenariosError: kCoachOffError);

  List<CoachScenario>? scenarioList;
  Object? scenariosError;
  List<CoachSessionSummary> sessionList;
  CoachSession? current;

  /// خطأ لكل طلب جلسة (get / فعل)
  Object? sessionError;
  Object? actionError;
  Object? barsError;
  /// لما مش null: القراءات (السيناريوهات، الجلسة) بتستنّاه (حالة التحميل)
  Completer<void>? hold;
  int scenarioCalls = 0;
  int sessionCalls = 0;
  int advances = 0;
  final List<CoachOrderInput> orders = [];

  CoachSession _session() => current ?? (throw const ApiException(ApiErrorKind.notFound, statusCode: 404));

  Future<CoachSession> _act() async {
    if (actionError case final e?) throw e;
    return _session();
  }

  @override
  Future<List<CoachScenario>> scenarios() async {
    scenarioCalls++;
    if (hold case final h?) await h.future;
    if (scenariosError case final e?) throw e;
    return scenarioList ?? const [];
  }

  @override
  Future<List<CoachSessionSummary>> sessions() async => sessionList;

  @override
  Future<CoachSession> start(String scenarioKey, String step) => _act();

  @override
  Future<CoachSession> get(String id) async {
    sessionCalls++;
    if (hold case final h?) await h.future;
    if (sessionError case final e?) throw e;
    return _session();
  }

  @override
  Future<List<Candle>> bars(String id, Timeframe timeframe) async {
    if (barsError case final e?) throw e;
    return [
      for (var i = 0; i < 30; i++)
        Candle(
            time: DateTime.utc(2022, 9, 12).add(Duration(minutes: 15 * i)),
            open: 1700.0 + i,
            high: 1702.0 + i,
            low: 1699.0 + i,
            close: 1701.0 + i,
            volume: 0),
    ];
  }

  @override
  Future<CoachSession> advance(String id, {int steps = 1, bool toNextEvent = false}) {
    advances += steps;
    return _act();
  }

  @override
  Future<CoachSession> placeOrder(String id, CoachOrderInput order) {
    orders.add(order);
    return _act();
  }

  @override
  Future<CoachSession> cancelOrder(String id, int orderId) => _act();

  @override
  Future<CoachSession> updateLevels(String id, int positionId, {double? stopLoss, double? takeProfit}) => _act();

  @override
  Future<CoachSession> closePosition(String id, int positionId, {double? lots}) => _act();

  @override
  Future<CoachSession> finish(String id) => _act();

  @override
  Future<CoachSession> abandon(String id) => _act();

  /// `POST .../report`: [rewritten] (إذا مش null) بيصير الجلسة الحالية
  CoachSession? rewritten;
  int reportCalls = 0;
  Completer<void>? reportHold;

  @override
  Future<CoachSession> regenerateReport(String id) async {
    reportCalls++;
    if (reportHold case final h?) await h.future;
    if (actionError case final e?) throw e;
    if (rewritten case final r?) current = r;
    return _session();
  }
}
