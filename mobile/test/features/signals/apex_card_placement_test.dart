// FINAL-APEX: the team's «GOLD APEX v5.06» card on the Signals tab. It sits right under the
// gold card and above the current setup, and it shows under exactly the condition it had on
// main: the server's GET /apex/overview answers `enabled: true`. Anything else (enabled false,
// an error, still loading) hides it, as on main. The real repository + parser + provider run
// here on an in-memory server (never the real network).

import 'dart:async';

import 'package:dio/dio.dart' show RequestOptions;
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/widgets/app_card.dart';
import 'package:trading_app/features/apex/data/apex_repository.dart';
import 'package:trading_app/features/coach/data/coach_repository.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_recommendations.dart';
import '../../helpers/fake_strategy_lab.dart';
import '../../helpers/test_app.dart';

const _apexKey = ValueKey('apex-hub-link');

/// GET /apex/overview as the backend sends it (`ApexOverview` schema)
Map<String, Object?> _overview({required bool enabled}) => {
      'enabled': enabled,
      'engine_version': '5.06.0',
      'active_symbols': ['XAUUSD'],
      'entitled': false,
      'subscription_required': true,
      'last_heartbeat_at': null,
      'heartbeat_age_seconds': null,
      'heartbeat_stale': true,
      'last_event_at': null,
      'open_setups_count': 0,
      'closed_summary': {'trades': 0, 'wins': 0, 'losses': 0, 'win_rate_pct': 0, 'total_r': 0, 'net_pnl_usd': 0},
      'onboarding_completed': false,
    };

Future<FakeApiAdapter> _pump(
  WidgetTester tester,
  FutureOr<FakeReply> Function(RequestOptions o) apexServer, {
  String locale = 'en',
  bool settle = true,
}) async {
  usePhoneSize(tester, height: 2400);
  final apex = FakeApiAdapter(apexServer);
  await tester.pumpWidget(await testScope(
    const TestApp(initialRoute: AppRoutes.signals),
    locale: locale,
    overrides: [
      ...aiSetupsOverrides(FakeAiSetupsServer(
        details: {
          'ai:setup-1':
              predictionDetailJson(predictionJson(setupId: 'setup-1', direction: 'sell', outcome: 'open'), state: 'ARMED'),
        },
      )),
      ...strategyLabOverrides(FakeStrategyLabRepository()),
      ...recommendationsOverrides(FakeRecommendationsServer()),
      coachAvailableProvider.overrideWith((ref) async => false),
      // the real ApiApexRepository → ApexOverview.fromJson → apexAvailableProvider
      apexRepositoryProvider.overrideWithValue(ApiApexRepository(fakeApiClient(apex))),
    ],
  ));
  if (settle) {
    await tester.pumpAndSettle();
  } else {
    await tester.pump();
  }
  return apex;
}

Finder _byKeyPrefix(String prefix) => find.byWidgetPredicate(
      (w) => w.key is ValueKey<String> && (w.key! as ValueKey<String>).value.startsWith(prefix),
    );

double _scrollY(WidgetTester tester) => tester.state<ScrollableState>(find.byType(Scrollable).first).position.pixels;

void main() {
  for (final locale in ['en', 'ar']) {
    testWidgets('enabled: the card shows once, between the gold card and the current setup ($locale)', (tester) async {
      final semantics = tester.ensureSemantics();
      final apex = await _pump(tester, (o) => FakeReply(200, _overview(enabled: true)), locale: locale);
      expect(apex.to('/apex/overview'), isNotEmpty);

      final card = find.byKey(_apexKey);
      expect(card, findsOneWidget);
      expect(find.text('GOLD APEX v5.06'), findsOneWidget);
      expect(
        find.text(locale == 'ar'
            ? 'إشارات حية · اللوت الشخصي · Multi-TP · رادار What-If'
            : 'Live Signals · Personal Lot · Multi-TP · What-If Radar'),
        findsOneWidget,
      );

      final goldBottom = tester.getBottomLeft(_byKeyPrefix('ai-header-')).dy + _scrollY(tester);
      await scrollTo(tester, card);
      final apexTop = tester.getTopLeft(card).dy + _scrollY(tester);
      final apexBottom = tester.getBottomLeft(card).dy + _scrollY(tester);
      final current = _byKeyPrefix('ai-current-');
      await scrollTo(tester, current);
      final currentTop = tester.getTopLeft(current).dy + _scrollY(tester);
      expect(goldBottom, lessThanOrEqualTo(apexTop), reason: 'right under the gold card');
      expect(apexBottom, lessThanOrEqualTo(currentTop), reason: 'above the current setup');

      // same tap target as on main: the card is a button that opens GOLD APEX
      await scrollTo(tester, card);
      final appCard = tester.widget<AppCard>(find.descendant(of: card, matching: find.byType(AppCard)));
      expect(appCard.onTap, isNotNull);
      expect(find.bySemanticsLabel(RegExp('^GOLD APEX v5.06')), findsOneWidget);
      expect(tester.takeException(), isNull);
      semantics.dispose();
    });
  }

  group('hidden under the same conditions as on main', () {
    testWidgets('the server says enabled: false', (tester) async {
      await _pump(tester, (o) => FakeReply(200, _overview(enabled: false)));
      expect(find.byKey(_apexKey), findsNothing);
      expect(_byKeyPrefix('ai-header-'), findsOneWidget);
      expect(_byKeyPrefix('ai-current-'), findsOneWidget);
    });

    for (final status in [401, 403, 404, 500, 503]) {
      testWidgets('the overview call fails ($status)', (tester) async {
        await _pump(tester, (o) => FakeReply(status, {'detail': 'nope'}));
        expect(find.byKey(_apexKey), findsNothing);
        expect(_byKeyPrefix('ai-header-'), findsOneWidget);
      });
    }

    testWidgets('the overview is still loading, then shows when it says enabled', (tester) async {
      final reply = Completer<FakeReply>();
      await _pump(tester, (o) => reply.future, settle: false);
      await tester.pump(const Duration(milliseconds: 300));
      expect(find.byKey(_apexKey), findsNothing);
      reply.complete(FakeReply(200, _overview(enabled: true)));
      await tester.pumpAndSettle();
      expect(find.byKey(_apexKey), findsOneWidget);
    });
  });
}
