import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/widgets/markdown_text.dart';
import 'package:trading_app/features/coach/data/coach_models.dart';
import 'package:trading_app/features/coach/data/coach_repository.dart';
import 'package:trading_app/features/coach/views/coach_screen.dart';
import 'package:trading_app/features/coach/views/coach_session_screen.dart';
import 'package:trading_app/features/markets/models/market_models.dart';

import '../../helpers/test_app.dart';

/// المدرّب التدريبي: قراءة جلسة حقيقية مسجّلة من الخادم (نفس fixture الويب)،
/// قائمة السيناريوهات، الإعادة (التالي بيستدعي advance)، والتقرير.
Map<String, Object?> _fixture() => jsonDecode(File('test/features/coach/coach_session_finished.json').readAsStringSync()) as Map<String, Object?>;

CoachSession sessionFor(String status) => _session(status: status);

CoachSession _withPosition() {
  final json = _fixture()
    ..['status'] = 'active'
    ..['score'] = null
    ..['report'] = null
    ..['positions'] = [
      {'id': 7, 'side': 'buy', 'lots': 0.1, 'entry_price': 1700.0, 'entry_time': '2022-09-13T12:00:00Z', 'open_pnl': 12.5},
    ];
  return CoachSession.fromJson(json)!;
}

CoachSession _session({String status = 'finished'}) {
  final json = _fixture()..['status'] = status;
  if (status == 'active') {
    json['score'] = null;
    json['report'] = null;
  }
  return CoachSession.fromJson(json)!;
}

final class FakeCoachRepository implements CoachRepository {
  FakeCoachRepository({required this.current});

  CoachSession current;
  int advances = 0;
  final List<CoachOrderInput> orders = [];

  @override
  Future<List<CoachScenario>> scenarios() async => [
        current.scenario,
        CoachScenario.fromJson(Json({..._fixture()['scenario']! as Map<String, Object?>, 'key': 'gold-covid-2020-03', 'title_en': 'COVID crash', 'available': false}))!,
      ];

  @override
  Future<List<CoachSessionSummary>> sessions() async => [];

  @override
  Future<CoachSession> start(String scenarioKey, String step) async => current;

  /// `POST .../report`: [rewritten] (إذا مش null) بيصير الجلسة الحالية
  CoachSession? rewritten;
  int reportCalls = 0;
  Object? reportError;

  @override
  Future<CoachSession> regenerateReport(String id) async {
    reportCalls++;
    if (reportError case final e?) throw e;
    if (rewritten case final r?) current = r;
    return current;
  }

  @override
  Future<CoachSession> get(String id) async => current;

  @override
  Future<List<Candle>> bars(String id, Timeframe timeframe) async => [
        for (var i = 0; i < 30; i++) Candle(time: DateTime.utc(2022, 9, 12).add(Duration(minutes: 15 * i)), open: 1700.0 + i, high: 1702.0 + i, low: 1699.0 + i, close: 1701.0 + i, volume: 0),
      ];

  @override
  Future<CoachSession> advance(String id, {int steps = 1, bool toNextEvent = false}) async {
    advances += steps;
    return current;
  }

  @override
  Future<CoachSession> placeOrder(String id, CoachOrderInput order) async {
    orders.add(order);
    return current;
  }

  @override
  Future<CoachSession> cancelOrder(String id, int orderId) async => current;

  @override
  Future<CoachSession> updateLevels(String id, int positionId, {double? stopLoss, double? takeProfit}) async => current;

  @override
  Future<CoachSession> closePosition(String id, int positionId, {double? lots}) async {
    closedLots = lots;
    return current;
  }

  double? closedLots;

  @override
  Future<CoachSession> finish(String id) async => current;

  @override
  Future<CoachSession> abandon(String id) async => current;
}

String _texts(WidgetTester tester) => tester.widgetList<Text>(find.byType(Text)).map((t) => t.data ?? '').join('\n');

void main() {
  test('reads a recorded server session', () {
    final s = _session();
    expect(s.status, 'finished');
    expect(s.scenario.key, 'gold-rates-2022-09');
    expect(s.score!.total, 40);
    expect(s.score!.grade, 'D');
    expect(s.score!.axes.keys, containsAll(['risk', 'execution', 'discipline', 'outcome']));
    expect(s.trades, hasLength(2));
    expect(s.report!.fromModel, isFalse);
    expect(s.report!.summary, isNotEmpty);
  });

  test('half lots stay on the step and above the minimum', () {
    expect(coachHalfLots(0.1, 0.01, 0.01), 0.05);
    expect(coachHalfLots(0.03, 0.01, 0.01), 0.02);
    expect(coachHalfLots(0.01, 0.01, 0.01), isNull);
  });

  test('order input sends no price for a market order', () {
    const order = CoachOrderInput(side: 'buy', type: 'market', lots: 0.1, price: 1700, stopLoss: 1690, note: '  ');
    expect(order.toJson(), containsPair('price', null));
    expect(order.toJson(), containsPair('note', null));
    expect(order.toJson(), containsPair('stop_loss', 1690.0));
  });

  for (final locale in ['en', 'ar']) {
    // C1: كان "available and coming soon"؛ هلق السيناريو المش متاح مخفي (§2 ولا "قريبًا")
    testWidgets('scenario list: available shown, unavailable hidden ($locale)', (tester) async {
      usePhoneSize(tester, height: 2400);
      final repo = FakeCoachRepository(current: _session());
      await tester.pumpWidget(await testScope(
        const TestApp(home: CoachScreen()),
        locale: locale,
        overrides: [coachRepositoryProvider.overrideWithValue(repo)],
      ));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      final texts = _texts(tester);
      expect(texts, contains(locale == 'en' ? 'Trading coach' : 'المدرّب التدريبي'));
      expect(texts, isNot(contains(locale == 'en' ? 'Coming soon' : 'قريبًا')));
      expect(texts, contains(repo.current.scenario.title(locale == 'ar')));
      expect(texts, isNot(contains('COVID crash')), reason: 'available: false is hidden');
    });

    testWidgets('replay: next asks the server ($locale)', (tester) async {
      usePhoneSize(tester, height: 2400);
      final repo = FakeCoachRepository(current: _session(status: 'active'));
      await tester.pumpWidget(await testScope(
        TestApp(home: CoachSessionScreen(sessionId: repo.current.id)),
        locale: locale,
        overrides: [coachRepositoryProvider.overrideWithValue(repo)],
      ));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      await tester.tap(find.text(locale == 'en' ? 'Next ${repo.current.step}' : 'التالي ${repo.current.step}'));
      await tester.pumpAndSettle();
      expect(repo.advances, 1);
      await tester.tap(find.text('\u2066×10\u2069'));
      await tester.pumpAndSettle();
      expect(repo.advances, 11);
    });

    testWidgets('partial close sends half the lots ($locale)', (tester) async {
      usePhoneSize(tester, height: 2400);
      final repo = FakeCoachRepository(current: _withPosition());
      await tester.pumpWidget(await testScope(
        TestApp(home: CoachSessionScreen(sessionId: repo.current.id)),
        locale: locale,
        overrides: [coachRepositoryProvider.overrideWithValue(repo)],
      ));
      await tester.pumpAndSettle();
      final label = locale == 'en' ? 'Close part' : 'سكّر جزء';
      await tester.tap(find.widgetWithText(TextButton, label));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      await tester.tap(find.text(label).last);
      await tester.pumpAndSettle();
      expect(repo.closedLots, 0.05);
    });

    testWidgets('finished session shows the score and report ($locale)', (tester) async {
      usePhoneSize(tester, height: 3200);
      final repo = FakeCoachRepository(current: _session());
      await tester.pumpWidget(await testScope(
        TestApp(home: CoachSessionScreen(sessionId: repo.current.id)),
        locale: locale,
        overrides: [coachRepositoryProvider.overrideWithValue(repo)],
      ));
      await tester.pumpAndSettle();
      expect(tester.takeException(), isNull);
      final texts = _texts(tester);
      expect(texts, contains('40'));
      expect(texts, contains('D'));
      // C1: الملخّص بـ MarkdownText (باتجاه كل فقرة)
      expect(tester.widgetList<MarkdownText>(find.byType(MarkdownText)).map((m) => m.source), contains(repo.current.report!.summary));
      expect(texts, contains(locale == 'en' ? 'Coach’s report' : 'تقرير المدرّب'));
    });
  }
}
