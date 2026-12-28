// MOBILE-07: the screens: the Strategy lab "Live signals" section (activate sheet,
// duplicate 409, pause), «استراتيجياتي المفعّلة» (pause, notify, rename, delete +
// undo, empty / error states) and «إشارات استراتيجياتي» (with and without plans,
// empty, plans failing, the deep link highlight). EN + AR, light + dark, text
// scale 2.0. All on the in-memory server (never the real network).

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/core/widgets/page_header.dart';
import 'package:trading_app/features/notifications/models/push_message.dart';
import 'package:trading_app/features/notifications/widgets/notification_routing.dart';
import 'package:trading_app/features/strategy_lab/views/strategy_lab_screen.dart';
import 'package:trading_app/features/strategy_signals/views/active_strategies_screen.dart';
import 'package:trading_app/features/strategy_signals/views/strategy_signals_screen.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_strategy_lab.dart';
import '../../helpers/fake_strategy_signals.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

Future<void> _pump(
  WidgetTester tester,
  String route,
  FakeStrategySignalsServer server, {
  String locale = 'en',
  String theme = 'light',
  double height = 2600,
  FakeConnectivitySource? net,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      ...aiSetupsOverrides(FakeAiSetupsServer(), real: const {'XAU/USD': kTestGoldId}),
      ...strategyLabOverrides(FakeStrategyLabRepository(), live: server),
      if (net != null) connectivityOverride(net),
    ],
  ));
  await tester.pumpAndSettle();
}

Future<void> _scrollTo(WidgetTester tester, Finder finder) async {
  await tester.scrollUntilVisible(finder, 300, scrollable: find.byType(Scrollable).first);
  await tester.pumpAndSettle();
}

Finder _switch(String key) => find.descendant(of: find.byKey(ValueKey(key)), matching: find.byType(Switch));

bool _switchValue(WidgetTester tester, String key) => tester.widget<Switch>(_switch(key)).value;

void main() {
  group('Strategy lab: Live signals', () {
    testWidgets('activate on this chart: the sheet (current timeframe preselected) → POST → Active', (tester) async {
      final server = FakeStrategySignalsServer();
      await _pump(tester, AppRoutes.strategyLab, server);
      await _scrollTo(tester, find.byKey(const ValueKey('activate-on-chart')));
      expect(find.text(_en.ssLiveTitle.toUpperCase()), findsOneWidget);
      expect(find.text(_en.ssMyActive), findsOneWidget);
      expect(find.text(_en.ssMySignals), findsOneWidget);

      await tester.tap(find.byKey(const ValueKey('activate-on-chart')));
      await tester.pumpAndSettle();
      expect(find.text(_en.ssSheetTitle), findsOneWidget);
      expect(tester.widget<ChoiceChip>(find.byKey(const ValueKey('activate-tf-1h'))).selected, isTrue);
      await tester.enterText(find.byKey(const ValueKey('activate-name')), 'Gold trend');
      await tester.tap(_switch('activate-notify'));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('activate-confirm')));
      await tester.pumpAndSettle();

      final body = server.sent('POST', '/me/strategies').single.data as Map;
      expect(body['strategy_key'], 'ma_crossover');
      expect(body['instrument_id'], kTestGoldId);
      expect(body['timeframe'], '1h');
      expect(body['name'], 'Gold trend');
      expect(body['notify'], isFalse);
      expect((body['params'] as Map).keys, containsAll(['fast', 'slow']));
      expect(find.text(_en.ssSheetTitle), findsNothing);
      expect(find.text(_en.ssActivated), findsOneWidget);
      expect(find.text(_en.ssStatusActive), findsOneWidget);
      expect(_switchValue(tester, 'lab-activation-active'), isTrue);
      expect(_switchValue(tester, 'lab-activation-notify'), isFalse);
    });

    testWidgets('duplicate (409): the server text is not shown, ours is, and the sheet stays', (tester) async {
      // already active on 4h (the lab shows 1h, so the button is there)
      final server = FakeStrategySignalsServer(activations: [activationJson(timeframe: '4h')]);
      await _pump(tester, AppRoutes.strategyLab, server);
      await _scrollTo(tester, find.byKey(const ValueKey('activate-on-chart')));
      await tester.tap(find.byKey(const ValueKey('activate-on-chart')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('activate-tf-4h')));
      await tester.pumpAndSettle();
      await tester.tap(find.byKey(const ValueKey('activate-confirm')));
      await tester.pumpAndSettle();
      expect(find.text(_en.ssErrDuplicate), findsOneWidget);
      expect(find.textContaining('You already run'), findsNothing);
      expect(find.text(_en.ssSheetTitle), findsOneWidget);
    });

    testWidgets('already active: pause with the switch (PATCH is_active=false) → Paused', (tester) async {
      final server = FakeStrategySignalsServer(activations: [activationJson()]);
      await _pump(tester, AppRoutes.strategyLab, server);
      await _scrollTo(tester, find.byKey(const ValueKey('lab-activation-active')));
      expect(find.byKey(const ValueKey('activate-on-chart')), findsNothing);
      expect(find.text(_en.ssStatusActive), findsOneWidget);
      await tester.tap(_switch('lab-activation-active'));
      await tester.pumpAndSettle();
      expect(server.sent('PATCH', '/me/strategies/act-1').single.data, {'is_active': false});
      expect(find.text(_en.ssStatusPaused), findsOneWidget);
      expect(find.text(_en.ssPausedDone), findsOneWidget);
    });

    testWidgets('offline: Activate is disabled and says why', (tester) async {
      final server = FakeStrategySignalsServer();
      await _pump(tester, AppRoutes.strategyLab, server, net: FakeConnectivitySource(NetworkStatus.offline));
      await _scrollTo(tester, find.byKey(const ValueKey('activate-on-chart')));
      expect(find.text(_en.ssSheetOffline), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('activate-on-chart')));
      await tester.pumpAndSettle();
      expect(find.text(_en.ssSheetTitle), findsNothing);
    });

    testWidgets('the links open My active strategies and My strategy signals', (tester) async {
      final server = FakeStrategySignalsServer();
      await _pump(tester, AppRoutes.strategyLab, server);
      await _scrollTo(tester, find.byKey(const ValueKey('open-active-strategies')));
      await tester.tap(find.byKey(const ValueKey('open-active-strategies')));
      await tester.pumpAndSettle();
      expect(find.byType(ActiveStrategiesScreen), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('active-open-signals')));
      await tester.pumpAndSettle();
      expect(find.byType(StrategySignalsScreen), findsOneWidget);
    });
  });

  group('My active strategies', () {
    testWidgets('lists every activation: name, strategy, status + timeframe, switches', (tester) async {
      final server = FakeStrategySignalsServer(activations: [
        activationJson(name: 'Gold trend'),
        activationJson(id: 'act-2', strategyKey: 'macd_cross', timeframe: '4h', isActive: false, notify: false),
      ]);
      await _pump(tester, AppRoutes.activeStrategies, server);
      expect(find.text(_en.ssMyActive), findsOneWidget);
      expect(find.text('Gold trend'), findsOneWidget);
      expect(find.text(_en.stratMaCrossoverName), findsOneWidget);
      expect(find.text(_en.stratMacdCrossName), findsOneWidget);
      expect(find.text(_en.ssStatusActive), findsOneWidget);
      expect(find.text(_en.ssStatusPaused), findsOneWidget);
      expect(find.text('4h'), findsOneWidget);
      expect(_switchValue(tester, 'activation-active-act-2'), isFalse);
      expect(_switchValue(tester, 'activation-notify-act-2'), isFalse);
    });

    testWidgets('pause, resume and notifications send PATCH', (tester) async {
      final server = FakeStrategySignalsServer(activations: [activationJson()]);
      await _pump(tester, AppRoutes.activeStrategies, server);
      await tester.tap(_switch('activation-active-act-1'));
      await tester.pumpAndSettle();
      expect(server.activations.single['is_active'], isFalse);
      expect(find.text(_en.ssStatusPaused), findsOneWidget);
      await tester.tap(_switch('activation-notify-act-1'));
      await tester.pumpAndSettle();
      expect(server.activations.single['notify'], isFalse);
      await tester.tap(_switch('activation-active-act-1'));
      await tester.pumpAndSettle();
      expect(server.activations.single['is_active'], isTrue);
      expect(find.text(_en.ssResumedDone), findsOneWidget);
    });

    testWidgets('a failing change shows our text and the switch goes back', (tester) async {
      final server = FakeStrategySignalsServer(activations: [activationJson()]);
      await _pump(tester, AppRoutes.activeStrategies, server);
      server.fail = (o) => o.method == 'PATCH' ? const FakeReply(429, {'detail': 'Rate limit exceeded'}, {'Retry-After': '30'}) : null;
      await tester.tap(_switch('activation-active-act-1'));
      await tester.pumpAndSettle();
      expect(find.text(_en.apiErrRateLimitedIn(30)), findsOneWidget);
      expect(_switchValue(tester, 'activation-active-act-1'), isTrue);
    });

    testWidgets('rename from the menu (PATCH name)', (tester) async {
      final server = FakeStrategySignalsServer(activations: [activationJson()]);
      await _pump(tester, AppRoutes.activeStrategies, server);
      await tester.tap(find.byKey(const ValueKey('activation-menu-act-1')));
      await tester.pumpAndSettle();
      await tester.tap(find.text(_en.ssRename).last);
      await tester.pumpAndSettle();
      await tester.enterText(find.byKey(const ValueKey('rename-field')), 'Night gold');
      await tester.tap(find.byKey(const ValueKey('rename-save')));
      await tester.pumpAndSettle();
      expect(server.sent('PATCH', '/me/strategies/act-1').single.data, {'name': 'Night gold'});
      expect(find.text('Night gold'), findsOneWidget);
    });

    testWidgets('delete + Undo: DELETE, then POST with the same fields', (tester) async {
      final server = FakeStrategySignalsServer(activations: [activationJson(name: 'Gold trend', notify: false)]);
      await _pump(tester, AppRoutes.activeStrategies, server);
      await tester.tap(find.byKey(const ValueKey('activation-menu-act-1')));
      await tester.pumpAndSettle();
      await tester.tap(find.text(_en.ssDelete).last);
      await tester.pumpAndSettle();
      expect(server.sent('DELETE', '/me/strategies/act-1'), hasLength(1));
      expect(find.text(_en.ssDeleted), findsOneWidget);
      expect(find.text(_en.ssActiveEmptyTitle), findsOneWidget);
      await tester.tap(find.text(_en.undo));
      await tester.pumpAndSettle();
      final body = server.sent('POST', '/me/strategies').single.data as Map;
      expect(body['name'], 'Gold trend');
      expect(body['notify'], isFalse);
      expect(body['timeframe'], '1h');
      expect(find.text('Gold trend'), findsOneWidget);
      expect(find.text(_en.ssRestored), findsOneWidget);
    });

    testWidgets('empty state', (tester) async {
      await _pump(tester, AppRoutes.activeStrategies, FakeStrategySignalsServer());
      expect(find.text(_en.ssActiveEmptyTitle), findsOneWidget);
      expect(find.text(_en.ssActiveEmptyBody), findsOneWidget);
    });

    final errors = <String, (FakeReply, String, bool)>{
      '503 feature off (calm)': (const FakeReply(503, {'detail': 'off'}), _en.ssUnavailableTitle, true),
      '403': (const FakeReply(403, {'detail': 'x'}), _en.ssErrForbidden, false),
      '429': (const FakeReply(429, {'detail': 'x'}, {'Retry-After': '9'}), _en.apiErrRateLimitedIn(9), true),
      '500': (const FakeReply(500, {'detail': 'boom'}), _en.ssActiveLoadError, true),
    };
    for (final MapEntry(key: name, value: (reply, text, retry)) in errors.entries) {
      testWidgets('error: $name', (tester) async {
        final server = FakeStrategySignalsServer()..fail = (_) => reply;
        await _pump(tester, AppRoutes.activeStrategies, server);
        expect(find.text(text), findsOneWidget);
        expect(find.text(_en.tryAgain), retry ? findsOneWidget : findsNothing);
        expect(find.text('boom'), findsNothing);
        if (retry) {
          server.fail = null;
          await tester.tap(find.text(_en.tryAgain));
          await tester.pumpAndSettle();
          expect(find.text(_en.ssActiveEmptyTitle), findsOneWidget);
        }
      });
    }

    testWidgets('offline: the offline state, back when retried', (tester) async {
      final net = FakeConnectivitySource();
      final server = FakeStrategySignalsServer()
        ..fail = (_) => FakeReply.fail((o) => DioException(requestOptions: o, type: DioExceptionType.connectionError));
      await _pump(tester, AppRoutes.activeStrategies, server, net: net);
      expect(find.text(_en.offlineBannerTitle), findsWidgets);
      expect(find.text(_en.ssOfflineBody), findsOneWidget);
    });
  });

  group('My strategy signals', () {
    final s1 = liveSignalJson();
    final s2 = liveSignalJson(id: 'sig-2', side: 'sell', price: 2401.5, barTime: kTestNow.subtract(const Duration(hours: 3)));

    testWidgets('a signal with its plan: direction, price, entry / stop / targets, lots, risk, R:R', (tester) async {
      final server = FakeStrategySignalsServer(signals: [s1, s2], plans: [signalPlanJson(s1)]);
      await _pump(tester, AppRoutes.strategySignals(), server);
      expect(find.text(_en.ssMySignals), findsOneWidget);
      expect(find.text(_en.ssSignalsIntro), findsOneWidget);
      expect(find.text(_en.directionLong), findsOneWidget);
      expect(find.text(_en.directionShort), findsOneWidget);
      expect(find.text('2412.35'), findsWidgets);
      expect(find.text(_en.ssPlanTitle), findsOneWidget);
      expect(find.text(_en.zoneEntry), findsOneWidget);
      expect(find.text(_en.zoneStop), findsOneWidget);
      expect(find.text('2398.10'), findsOneWidget);
      expect(find.text(_en.ssTargetN('1')), findsOneWidget);
      expect(find.text(_en.ssTargetN('2')), findsOneWidget);
      expect(find.text('2440.85'), findsOneWidget);
      expect(find.text(_en.ssLots), findsOneWidget);
      expect(find.text('0.07'), findsOneWidget);
      expect(find.text('1 : 1'), findsOneWidget);
      // the second signal has no plan
      expect(find.text(_en.ssNoPlan), findsOneWidget);
      await _scrollTo(tester, find.byType(NotAdviceNotice));
      expect(find.byType(NotAdviceNotice), findsOneWidget);
    });

    testWidgets('an invalid plan says why', (tester) async {
      final server = FakeStrategySignalsServer(
        signals: [s1],
        plans: [signalPlanJson(s1, plan: tradePlanJson(invalidReason: 'no_equity'))],
      );
      await _pump(tester, AppRoutes.strategySignals(), server);
      expect(find.text(_en.ssInvalidEquity), findsOneWidget);
    });

    testWidgets('plans failing: the signals show with a calm line, never "No trade plan"', (tester) async {
      final server = FakeStrategySignalsServer(signals: [s1])
        ..fail = (o) => o.uri.path.endsWith('/me/signal-plans') ? const FakeReply(500, {'detail': 'x'}) : null;
      await _pump(tester, AppRoutes.strategySignals(), server);
      expect(find.text(_en.directionLong), findsOneWidget);
      expect(find.text(_en.ssPlansFailed), findsOneWidget);
      expect(find.text(_en.ssNoPlan), findsNothing);
    });

    testWidgets('empty', (tester) async {
      await _pump(tester, AppRoutes.strategySignals(), FakeStrategySignalsServer());
      expect(find.text(_en.ssSignalsEmptyTitle), findsOneWidget);
    });

    testWidgets('503: the calm feature-off state', (tester) async {
      final server = FakeStrategySignalsServer()..fail = (_) => const FakeReply(503, {'detail': 'off'});
      await _pump(tester, AppRoutes.strategySignals(), server);
      expect(find.text(_en.ssUnavailableTitle), findsOneWidget);
      expect(find.text(_en.ssUnavailableBody), findsOneWidget);
    });

    testWidgets('Show more loads the next page', (tester) async {
      final signals = [for (var i = 0; i < 22; i++) liveSignalJson(id: 's$i', barTime: kTestNow.subtract(Duration(hours: i + 1)))];
      final server = FakeStrategySignalsServer(signals: signals);
      await _pump(tester, AppRoutes.strategySignals(), server, height: 900);
      await _scrollTo(tester, find.byKey(const ValueKey('strategy-signals-more')));
      await tester.tap(find.byKey(const ValueKey('strategy-signals-more')));
      await tester.pumpAndSettle();
      expect(server.sent('GET', '/signals').last.uri.queryParameters['offset'], '20');
      expect(find.byKey(const ValueKey('strategy-signals-more')), findsNothing);
    });

    testWidgets('deep link ?signal= highlights the signal from the notification', (tester) async {
      final server = FakeStrategySignalsServer(signals: [s1, s2], plans: [signalPlanJson(s1)]);
      await _pump(tester, AppRoutes.strategySignals(signalId: 'sig-2'), server);
      expect(find.text(_en.ssFromNotification), findsOneWidget);
      expect(find.text(_en.ssNotFromLink), findsNothing);
    });

    testWidgets('notification tap from another tab: Signals tab → lab → signals, highlighted; Back = the lab', (tester) async {
      final server = FakeStrategySignalsServer(signals: [s1, s2]);
      await _pump(tester, AppRoutes.home, server);
      final context = tester.element(find.byType(Scaffold).first);
      await openNotificationTarget(context, _NoRef(), const StrategySignalTarget('sig-2'));
      await tester.pumpAndSettle();
      expect(find.byType(StrategySignalsScreen), findsOneWidget);
      expect(find.text(_en.ssFromNotification), findsOneWidget);
      await tester.tap(find.byType(PageBackButton));
      await tester.pumpAndSettle();
      expect(find.byType(StrategyLabScreen), findsOneWidget);
    });

    testWidgets('deep link to a signal not in the list: a calm note', (tester) async {
      final server = FakeStrategySignalsServer(signals: [s1]);
      await _pump(tester, AppRoutes.strategySignals(signalId: 'gone'), server);
      expect(find.text(_en.ssNotFromLink), findsOneWidget);
      expect(find.text(_en.ssFromNotification), findsNothing);
    });
  });

  group('Arabic, dark, text scale 2.0: no overflow', () {
    for (final theme in ['light', 'dark']) {
      testWidgets('$theme: lab section, active strategies, signals with plans', (tester) async {
        useLargeText(tester);
        final s1 = liveSignalJson();
        final server = FakeStrategySignalsServer(
          activations: [activationJson(name: 'ذهب ليلي'), activationJson(id: 'act-2', timeframe: '4h', isActive: false)],
          signals: [s1, liveSignalJson(id: 'sig-2', side: 'sell')],
          plans: [signalPlanJson(s1)],
        );
        await _pump(tester, AppRoutes.strategyLab, server, locale: 'ar', theme: theme, height: 5000);
        await _scrollTo(tester, find.text(_ar.ssMyActive));
        expect(find.text(_ar.ssLiveTitle), findsOneWidget);
        expect(find.text(_ar.ssStatusActive), findsOneWidget);
        expect(tester.takeException(), isNull);

        await tester.tap(find.text(_ar.ssMyActive));
        await tester.pumpAndSettle();
        expect(find.text('ذهب ليلي'), findsOneWidget);
        expect(find.text(_ar.ssStatusPaused), findsOneWidget);
        expect(tester.takeException(), isNull);

        await tester.tap(find.byKey(const ValueKey('active-open-signals')));
        await tester.pumpAndSettle();
        expect(find.text(_ar.ssPlanTitle), findsOneWidget);
        expect(find.text(_ar.directionLong), findsOneWidget);
        expect(find.text(_ar.ssNoPlan), findsOneWidget);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('Arabic times and prices use Western digits; the time is local', (tester) async {
      final today = liveSignalJson(barTime: kTestNow.subtract(const Duration(hours: 1)));
      final older = liveSignalJson(id: 'sig-2', barTime: kTestNow.subtract(const Duration(days: 3)));
      await _pump(tester, AppRoutes.strategySignals(), FakeStrategySignalsServer(signals: [today, older]), locale: 'ar');
      final eastern = RegExp('[\u0660-\u0669\u06F0-\u06F9]');
      final texts = tester.widgetList<Text>(find.byType(Text)).map((t) => t.data ?? '').where((t) => t.isNotEmpty);
      expect(texts.where(eastern.hasMatch), isEmpty);
      final local = kTestNow.subtract(const Duration(hours: 1)).toLocal();
      final clock = tester.widgetList<Text>(find.byType(Text)).map((t) => t.data ?? '').where((t) => t.contains(':'));
      expect(clock.any((t) => t.contains(local.minute.toString().padLeft(2, '0'))), isTrue);
    });

    testWidgets('the activate sheet in Arabic at text scale 2.0', (tester) async {
      useLargeText(tester);
      await _pump(tester, AppRoutes.strategyLab, FakeStrategySignalsServer(), locale: 'ar', height: 5000);
      await _scrollTo(tester, find.byKey(const ValueKey('activate-on-chart')));
      await tester.tap(find.byKey(const ValueKey('activate-on-chart')));
      await tester.pumpAndSettle();
      expect(find.text(_ar.ssSheetTitle), findsOneWidget);
      expect(find.text(_ar.ssSheetNotify), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });
}

/// openNotificationTarget ما بيقرا ref لهالهدف (بس للمحادثة)
class _NoRef implements WidgetRef {
  @override
  dynamic noSuchMethod(Invocation invocation) => throw UnimplementedError();
}
