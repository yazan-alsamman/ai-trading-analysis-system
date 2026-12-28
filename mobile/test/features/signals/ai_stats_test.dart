// MOBILE-AI-STATS: "AI performance" from `GET /predictions/stats` (all resolved
// AI setups on the server, not the loaded history page): parsing, the Wilson
// 95% lower bound, every error code, zero predictions, small sample from the
// server count, the period selector (`from`), the help sheet, 503 calm, and
// EN/AR + light/dark at text scale 2.0. Fake Dio only, never the network.

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_context.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/core/widgets/stat_tiles.dart';
import 'package:trading_app/features/signals/data/ai_setups_repository.dart';
import 'package:trading_app/features/signals/models/ai_setup_stats.dart';
import 'package:trading_app/features/signals/widgets/ai_hit_rate_help_sheet.dart';
import 'package:trading_app/features/signals/widgets/ai_setup_widgets.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/test_app.dart';

ApiAiSetupsRepository _repo(FakeAiSetupsServer server) => ApiAiSetupsRepository(fakeApiClient(server.adapter));

Future<Object?> _failure(Future<Object?> Function() call) async {
  try {
    await call();
    return null;
  } catch (e) {
    return e;
  }
}

Future<void> _pump(
  WidgetTester tester, {
  FakeAiSetupsServer? server,
  String locale = 'en',
  String theme = 'light',
  double height = 3000,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(initialRoute: AppRoutes.signals),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: aiSetupsOverrides(server ?? FakeAiSetupsServer()),
  ));
  await tester.pumpAndSettle();
}

Finder _inTiles(String text) => find.descendant(of: find.byType(StatTiles), matching: find.text(text));

void main() {
  // ── Model + Wilson ──────────────────────────────────────────

  group('parsing', () {
    test('Wilson 95% lower bound: known values, 0 for none, never below 0', () {
      expect(wilsonLowerBound(0, 0), isNull);
      expect(wilsonLowerBound(7, 10), closeTo(0.3968, 0.0005));
      expect(wilsonLowerBound(10, 10), closeTo(0.7225, 0.0005));
      expect(wilsonLowerBound(1, 3), closeTo(0.0615, 0.0005));
      expect(wilsonLowerBound(0, 5), 0);
      expect(wilsonLowerBound(300, 500)!, lessThan(0.6));
    });

    test('PredictionStats → counts, hit rate, lower bound from tp / (tp + sl), mean R', () {
      final s = AiSetupStats.fromJson(
          Json.from(predictionStatsJson(total: 60, open: 4, tp: 7, sl: 3, expired: 46, excluded: 2, meanR: 0.35))!)!;
      expect(s.total, 60);
      expect(s.open, 4);
      expect(s.resolved, 56);
      expect(s.targetHits, 7);
      expect(s.stopHits, 3);
      expect(s.expired, 46);
      expect(s.excluded, 2);
      expect(s.decided, 10);
      expect(s.hitRate, closeTo(0.7, 1e-9));
      expect(s.hitRateLower, closeTo(0.3968, 0.0005));
      expect(s.averageR, 0.35);
      expect(s.isEmpty, isFalse);
      // the small-sample count is the server's decided count (10), not the total
      expect(s.isSmallSample, isFalse);
    });

    test('zero predictions: empty, no rate, no bound, no mean R', () {
      final s = AiSetupStats.fromJson(Json.from(predictionStatsJson())!)!;
      expect(s.isEmpty, isTrue);
      expect(s.hitRate, isNull);
      expect(s.hitRateLower, isNull);
      expect(s.averageR, isNull);
      expect(s.isSmallSample, isTrue);
    });

    test('small sample: many setups but fewer than 10 decided', () {
      final s = AiSetupStats.fromJson(Json.from(predictionStatsJson(total: 80, tp: 5, sl: 3, expired: 72))!)!;
      expect(s.isSmallSample, isTrue);
    });

    test('a server hit_rate_lower wins over the app formula', () {
      final s = AiSetupStats.fromJson(Json.from({...predictionStatsJson(total: 10, tp: 7, sl: 3), 'hit_rate_lower': 0.41})!)!;
      expect(s.hitRateLower, 0.41);
    });

    test('missing core counts → null (not readable)', () {
      expect(AiSetupStats.fromJson(Json.from({'total': 3})!), isNull);
    });

    test('period → from (UTC, days back); all = no from', () {
      final now = DateTime.utc(2026, 10, 21, 14, 5);
      expect(AiStatsPeriod.days30.fromAt(now), DateTime.utc(2026, 9, 21, 14, 5));
      expect(AiStatsPeriod.days90.fromAt(now), DateTime.utc(2026, 7, 23, 14, 5));
      expect(AiStatsPeriod.all.fromAt(now), isNull);
    });
  });

  // ── Repository ──────────────────────────────────────────────

  group('repository stats()', () {
    test('GET /predictions/stats with source=ai, instrument_id and from (ISO UTC)', () async {
      final server = FakeAiSetupsServer(predictions: [
        predictionJson(setupId: 'a', generatedAt: kTestNow.subtract(const Duration(days: 5))),
        predictionJson(setupId: 'b', outcome: 'sl_hit', realizedR: -1, generatedAt: kTestNow.subtract(const Duration(days: 50))),
      ]);
      final from = kTestNow.subtract(const Duration(days: 30));
      final s = await _repo(server).stats(instrumentId: kTestGoldId, from: from);
      final req = server.sent('GET', '/predictions/stats').single;
      expect(req.uri.queryParameters['source'], 'ai');
      expect(req.uri.queryParameters['instrument_id'], kTestGoldId);
      expect(req.uri.queryParameters['from'], from.toUtc().toIso8601String());
      expect(req.uri.queryParameters['from'], endsWith('Z'));
      expect(s.total, 1);
      expect(s.targetHits, 1);
    });

    test('no from = all history', () async {
      final server = FakeAiSetupsServer(predictions: [predictionJson(setupId: 'a')]);
      await _repo(server).stats(instrumentId: kTestGoldId);
      expect(server.sent('GET', '/predictions/stats').single.uri.queryParameters.containsKey('from'), isFalse);
    });

    test('an unreadable body → server error', () async {
      final server = FakeAiSetupsServer()..statsReply = const FakeReply(200, ['x']);
      final e = await _failure(() => _repo(server).stats(instrumentId: kTestGoldId));
      expect(e, isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server));
    });

    final cases = <FakeReply, (ApiErrorKind, int?)>{
      const FakeReply(401, {'detail': 'Not authenticated'}): (ApiErrorKind.unauthorized, 401),
      const FakeReply(403, {'detail': 'Forbidden'}): (ApiErrorKind.forbidden, 403),
      const FakeReply(404, {'detail': 'Not found'}): (ApiErrorKind.notFound, 404),
      const FakeReply(409, {'detail': {'code': 'conflict', 'message': 'x'}}): (ApiErrorKind.conflict, 409),
      const FakeReply(422, {'detail': {'code': 'bad_filter', 'message': 'x'}}): (ApiErrorKind.validation, 422),
      const FakeReply(429, {'detail': 'Slow down'}, {'retry-after': '30'}): (ApiErrorKind.rateLimited, 429),
      const FakeReply(503, {'detail': 'off'}): (ApiErrorKind.server, 503),
      FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'no route')): (ApiErrorKind.network, null),
    };
    for (final MapEntry(key: reply, value: (kind, status)) in cases.entries) {
      test('error ${status ?? 'offline'} → $kind', () async {
        final server = FakeAiSetupsServer()..statsReply = reply;
        final e = await _failure(() => _repo(server).stats(instrumentId: kTestGoldId));
        expect(e, isA<ApiException>().having((e) => e.kind, 'kind', kind).having((e) => e.statusCode, 'status', status));
        if (status == 429) expect((e! as ApiException).retryAfter, const Duration(seconds: 30));
        if (status == 422) expect((e! as ApiException).code, 'bad_filter');
      });
    }
  });

  // ── Widget ──────────────────────────────────────────────────

  group('AI performance block', () {
    testWidgets('numbers come from the server stats, not the loaded page', (tester) async {
      final server = FakeAiSetupsServer(predictions: [predictionJson(setupId: 'only-one')])
        ..statsReply = FakeReply(200, predictionStatsJson(total: 57, open: 2, tp: 30, sl: 20, expired: 5, meanR: 0.4));
      await _pump(tester, server: server);
      expect(_inTiles('57'), findsOneWidget);
      expect(_inTiles('30'), findsOneWidget);
      expect(_inTiles('20'), findsOneWidget);
      expect(_inTiles('+0.40 R'), findsOneWidget);
      expect(find.text('60%'), findsOneWidget);
      // Wilson(30, 50) ≈ 0.4618
      expect(find.text('At least 46% with 95% confidence'), findsOneWidget);
      expect(find.bySemanticsLabel('Hit rate, 60%, At least 46% with 95% confidence'), findsOneWidget);
      // 50 decided: not a small sample even though the page has 1 item
      expect(find.text('Small sample'), findsNothing);
    });

    testWidgets('small sample: the count is the server one', (tester) async {
      final server = FakeAiSetupsServer(predictions: [for (var i = 0; i < 12; i++) predictionJson(setupId: 'p$i')])
        ..statsReply = FakeReply(200, predictionStatsJson(total: 40, tp: 5, sl: 3, expired: 32));
      await _pump(tester, server: server, height: 5000);
      expect(find.text('Small sample'), findsOneWidget);
    });

    testWidgets('zero predictions: no AI history at all = no block (as before)', (tester) async {
      await _pump(tester);
      expect(find.text('AI PERFORMANCE'), findsNothing);
      expect(find.byType(StatTiles), findsNothing);
      expect(find.text('No past setups yet.'), findsOneWidget);
    });

    testWidgets('zero predictions in a shorter period: selector stays, calm empty note', (tester) async {
      final server = FakeAiSetupsServer(predictions: [
        predictionJson(setupId: 'old', generatedAt: kTestNow.subtract(const Duration(days: 200))),
      ]);
      await _pump(tester, server: server);
      await tester.tap(find.text('30 days'));
      await tester.pumpAndSettle();
      expect(find.text('AI PERFORMANCE'), findsOneWidget);
      expect(find.text('No AI setups in this period.'), findsOneWidget);
      expect(find.byType(StatTiles), findsNothing);
      // back to all: the figures again
      await tester.tap(find.text('All'));
      await tester.pumpAndSettle();
      expect(find.byType(StatTiles), findsOneWidget);
    });

    testWidgets('no decided setup yet: no rate, a plain line instead', (tester) async {
      final server = FakeAiSetupsServer(predictions: [predictionJson(setupId: 'o', outcome: 'open', realizedR: null)]);
      await _pump(tester, server: server);
      expect(find.text('No setup has reached its target or stop yet.'), findsOneWidget);
      expect(find.textContaining('confidence'), findsNothing);
    });

    testWidgets('period change: a new request with from, figures for that period', (tester) async {
      final server = FakeAiSetupsServer(predictions: [
        predictionJson(setupId: 'recent', generatedAt: kTestNow.subtract(const Duration(days: 3))),
        predictionJson(setupId: 'old1', outcome: 'sl_hit', realizedR: -1, generatedAt: kTestNow.subtract(const Duration(days: 60))),
        predictionJson(setupId: 'old2', outcome: 'sl_hit', realizedR: -1, generatedAt: kTestNow.subtract(const Duration(days: 120))),
      ]);
      await _pump(tester, server: server, height: 4000);
      // default = all
      expect(server.sent('GET', '/predictions/stats').single.uri.queryParameters.containsKey('from'), isFalse);
      expect(_inTiles('3'), findsOneWidget);
      expect(find.text('33%'), findsOneWidget);

      await tester.tap(find.text('30 days'));
      await tester.pumpAndSettle();
      final req30 = server.sent('GET', '/predictions/stats').last;
      expect(req30.uri.queryParameters['from'], kTestNow.subtract(const Duration(days: 30)).toIso8601String());
      expect(_inTiles('1'), findsWidgets);
      expect(find.text('100%'), findsOneWidget);

      await tester.tap(find.text('90 days'));
      await tester.pumpAndSettle();
      expect(server.sent('GET', '/predictions/stats').last.uri.queryParameters['from'],
          kTestNow.subtract(const Duration(days: 90)).toIso8601String());
      expect(_inTiles('2'), findsWidgets);
      expect(find.text('50%'), findsOneWidget);
      // the history list is unchanged by the period (all 3 cards)
      expect(find.byType(AiPastSetupCard), findsNWidgets(3));
    });

    testWidgets('help sheet: title, Wilson explained, not-advice notice; closes', (tester) async {
      await _pump(tester, server: FakeAiSetupsServer(predictions: [predictionJson(setupId: 'a')]));
      await tester.tap(find.byTooltip('What does this mean?'));
      await tester.pumpAndSettle();
      expect(find.byType(AiHitRateHelpSheet), findsOneWidget);
      expect(find.text('How to read the hit rate'), findsOneWidget);
      expect(find.textContaining('Wilson lower bound'), findsOneWidget);
      expect(find.descendant(of: find.byType(AiHitRateHelpSheet), matching: find.byType(NotAdviceNotice)), findsOneWidget);
      await tester.tap(find.byTooltip('Close'));
      await tester.pumpAndSettle();
      expect(find.byType(AiHitRateHelpSheet), findsNothing);
    });

    testWidgets('503: calm message, no red error, no crash', (tester) async {
      final server = FakeAiSetupsServer(predictions: [predictionJson(setupId: 'a')])
        ..statsReply = const FakeReply(503, {'detail': 'off'});
      await _pump(tester, server: server);
      expect(find.text('AI performance isn’t available on the server right now. Please try again later.'), findsOneWidget);
      expect(find.byIcon(Icons.error_outline_rounded), findsNothing);
      // the history still shows
      expect(find.byType(AiPastSetupCard), findsOneWidget);
    });

    testWidgets('500: error + Try again recovers', (tester) async {
      final server = FakeAiSetupsServer(predictions: [predictionJson(setupId: 'a')])
        ..statsReply = const FakeReply(500, {'detail': 'boom'});
      await _pump(tester, server: server);
      expect(find.text('Couldn’t load AI performance.'), findsOneWidget);
      server.statsReply = null;
      await tester.tap(find.text('Try again').first);
      await tester.pumpAndSettle();
      expect(find.text('Couldn’t load AI performance.'), findsNothing);
      expect(find.text('100%'), findsOneWidget);
    });

    testWidgets('offline and 429 (Retry-After) texts', (tester) async {
      final server = FakeAiSetupsServer(predictions: [predictionJson(setupId: 'a')])
        ..statsReply = FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'no route'));
      await _pump(tester, server: server);
      expect(find.text('You’re offline. Check your connection and try again.'), findsWidgets);

      server.statsReply = const FakeReply(429, {'detail': 'Slow down'}, {'retry-after': '30'});
      await tester.tap(find.text('Try again').first);
      await tester.pumpAndSettle();
      expect(find.text('Too many requests. Try again in 30 s.'), findsOneWidget);
    });

    testWidgets('Arabic: Western digits; the number in the numeric style, words in the text style', (tester) async {
      final server = FakeAiSetupsServer()
        ..statsReply = FakeReply(200, predictionStatsJson(total: 57, tp: 30, sl: 20, expired: 7, meanR: 0.4));
      await _pump(tester, server: server, locale: 'ar');
      expect(find.text('الكل'), findsOneWidget);
      final rate = find.textContaining('60%');
      final lower = find.textContaining('لا تقل عن');
      expect(rate, findsOneWidget);
      expect(lower, findsOneWidget);
      final numFamily = tester.element(rate).type.numLarge.fontFamily;
      expect(tester.widget<Text>(rate).style!.fontFamily, numFamily);
      expect(tester.widget<Text>(lower).style!.fontFamily, isNot(numFamily));
      expect(find.textContaining(RegExp('[٠-٩]')), findsNothing);
    });

    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('text scale 2.0 ($locale, $theme): no overflow', (tester) async {
          useLargeText(tester);
          final server = FakeAiSetupsServer(predictions: [predictionJson(setupId: 'a')])
            ..statsReply = FakeReply(200, predictionStatsJson(total: 57, tp: 30, sl: 20, expired: 7, meanR: -0.25));
          await _pump(tester, server: server, locale: locale, theme: theme, height: 8000);
          expect(tester.takeException(), isNull);
          expect(find.byType(StatTiles), findsOneWidget);
          await tester.tap(find.byTooltip(locale == 'en' ? 'What does this mean?' : 'ماذا يعني هذا؟'));
          await tester.pumpAndSettle();
          expect(tester.takeException(), isNull);
          expect(find.byType(AiHitRateHelpSheet), findsOneWidget);
        });
      }
    }
  });
}
