// MOBILE-AI-TRADES: the screens of "I took this trade" + "AI trades I took": the
// section on the setup detail (button → sheet → Taken · Undo, 200 vs 201, 409, undo
// 404 / 409, ended setups), the list screen (open vs closed rows, summary of the
// loaded page, paging, empty, every error state), the Signals link, the Profile
// branch, and EN / AR × light / dark at text scale 2.0. Fake Dio only.

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/app/shell/shell_tab.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/ai_trades/views/ai_trades_screen.dart';
import 'package:trading_app/features/ai_trades/widgets/ai_take_sheet.dart';
import 'package:trading_app/features/signals/views/ai_setup_detail_screen.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_risk_profile.dart';
import '../../helpers/test_app.dart';

const _id = 'xauusd-intraday-buy:1h:low:202610211400:2400.5';

Map<String, Object?> _armed({String state = 'ARMED'}) => aiNotificationJson(
      'n-$state',
      aiSetupData(setupId: _id, state: state, validUntil: kTestNow.add(const Duration(hours: 2))),
    );

FakeReply _size({bool? taken = false, double lots = 0.25}) => FakeReply(200, {
      'setup_id': _id,
      'lots': lots,
      'risk_amount': 100,
      'margin_required': null,
      'feasible': true,
      'warnings': const [],
      'inputs': {'currency': 'USD', 'balance': 10000, 'risk_per_trade_pct': 1},
      if (taken != null) 'taken': taken,
    });

Future<FakeAiSetupsServer> _pump(
  WidgetTester tester,
  String route,
  FakeAiSetupsServer server, {
  String locale = 'en',
  String theme = 'light',
  double height = 3200,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      ...aiSetupsOverrides(server),
      riskServerOverride(FakeRiskProfileServer(profile: setRiskProfileJson())),
    ],
  ));
  await tester.pumpAndSettle();
  return server;
}

Future<void> _tap(WidgetTester tester, Finder finder) async {
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  await tester.tap(finder);
  await tester.pumpAndSettle();
}

Finder get _takeButton => find.byKey(const ValueKey('ai-take-button'));
Finder get _undoButton => find.byKey(const ValueKey('ai-untake-button'));

/// 3 rows: one open, one won (+1.50 R), one lost (−1.00 R)
List<Map<String, Object?>> _threeTrades() => [
      aiTradeJson(setupId: 'open-1', state: 'ACTIVE', takenAt: kTestNow.subtract(const Duration(hours: 1))),
      aiTradeJson(
        setupId: 'won-1',
        state: 'CLOSED',
        takenAt: kTestNow.subtract(const Duration(days: 1)),
        closedAt: kTestNow.subtract(const Duration(hours: 20)),
        realizedR: 1.5,
        pnl: 168.75,
      ),
      aiTradeJson(
        setupId: 'lost-1',
        state: 'CLOSED',
        direction: 'sell',
        takenAt: kTestNow.subtract(const Duration(days: 2)),
        closedAt: kTestNow.subtract(const Duration(days: 2, hours: -3)),
        realizedR: -1.0,
        pnl: -112.5,
      ),
    ];

void main() {
  group('setup detail: I took this trade', () {
    testWidgets('ARMED: button + journal note → sheet prefilled from /size → 201 → Taken · Undo → undo',
        (tester) async {
      final server = await _pump(
        tester,
        AppRoutes.aiSetup(_id),
        FakeAiSetupsServer(notifications: [_armed()], sizeReply: _size(lots: 0.12)),
      );
      expect(_takeButton, findsOneWidget);
      expect(find.text('I took this trade'), findsOneWidget);
      expect(find.text('Saves it to your personal journal in the app only. Nothing is sent to a broker.'), findsOneWidget);

      await _tap(tester, _takeButton);
      expect(find.byType(AiTakeSheet), findsOneWidget);
      expect(find.text('Save to my journal'), findsOneWidget);
      expect(find.text('A personal journal only. Nothing is sent to a broker and no real order is placed.'),
          findsOneWidget);
      final lots = tester.widget<TextField>(find.byKey(const ValueKey('ai-take-lots')));
      expect(lots.controller!.text, '0.12');
      expect(find.text('Suggested from your risk limits: 0.12'), findsOneWidget);
      expect(find.text('Leave it empty to use the setup’s entry: 2400.50'), findsOneWidget);
      await tester.enterText(find.byKey(const ValueKey('ai-take-entry')), '2401');
      await _tap(tester, find.text('Save to my journal'));

      expect(server.sent('POST', '/take').single.data, {'lots': 0.12, 'entry_price': 2401.0});
      expect(find.byType(AiTakeSheet), findsNothing);
      expect(find.text('Saved to your journal.'), findsOneWidget);
      expect(_takeButton, findsNothing);
      expect(find.text('In your journal: you took this trade'), findsOneWidget);
      expect(find.text('Your entry'), findsOneWidget);
      expect(find.text('2401.00'), findsOneWidget);
      expect(_undoButton, findsOneWidget);

      await _tap(tester, _undoButton);
      expect(server.sent('DELETE', '/take'), hasLength(1));
      expect(find.text('Removed from your journal.'), findsOneWidget);
      expect(_takeButton, findsOneWidget);
      expect(_undoButton, findsNothing);
    });

    testWidgets('200 (already taken on the server) → "It was already in your journal."', (tester) async {
      final server = await _pump(
        tester,
        AppRoutes.aiSetup(_id),
        FakeAiSetupsServer(
          notifications: [_armed()],
          sizeReply: _size(taken: null),
          takes: {_id: aiTakeJson(setupId: _id, lots: 0.3)},
        ),
      );
      await _tap(tester, _takeButton);
      await _tap(tester, find.text('Save to my journal'));
      expect(server.sent('POST', '/take'), hasLength(1));
      expect(find.text('It was already in your journal.'), findsOneWidget);
      expect(find.text('In your journal: you took this trade'), findsOneWidget);
      expect(find.text('0.3'), findsOneWidget);
    });

    testWidgets('409 (no longer ARMED / ACTIVE) → the reason inside the sheet, the draft stays', (tester) async {
      await _pump(
        tester,
        AppRoutes.aiSetup(_id),
        FakeAiSetupsServer(notifications: [_armed()], sizeReply: _size(), setupStates: {_id: 'CLOSED'}),
      );
      await _tap(tester, _takeButton);
      await _tap(tester, find.text('Save to my journal'));
      expect(find.byType(AiTakeSheet), findsOneWidget);
      expect(find.text('This setup can’t be recorded any more: it is no longer armed or active.'), findsOneWidget);
      expect(tester.widget<TextField>(find.byKey(const ValueKey('ai-take-lots'))).controller!.text, '0.25');
    });

    testWidgets('invalid size / price → field errors, no request', (tester) async {
      final server = await _pump(
        tester,
        AppRoutes.aiSetup(_id),
        FakeAiSetupsServer(notifications: [_armed()], sizeReply: _size()),
      );
      await _tap(tester, _takeButton);
      await tester.enterText(find.byKey(const ValueKey('ai-take-lots')), '0');
      await tester.enterText(find.byKey(const ValueKey('ai-take-entry')), '.');
      await _tap(tester, find.text('Save to my journal'));
      expect(find.text('Enter a size above 0.'), findsOneWidget);
      expect(find.text('Enter a price above 0, or leave it empty.'), findsOneWidget);
      expect(server.sent('POST', '/take'), isEmpty);
    });

    testWidgets('/size says taken → Taken · Undo from the start', (tester) async {
      await _pump(
        tester,
        AppRoutes.aiSetup(_id),
        FakeAiSetupsServer(notifications: [_armed()], sizeReply: _size(taken: true)),
      );
      expect(_takeButton, findsNothing);
      expect(find.text('In your journal: you took this trade'), findsOneWidget);
      expect(_undoButton, findsOneWidget);
    });

    testWidgets('undo 404 (not in the journal) → says so, button back', (tester) async {
      await _pump(
        tester,
        AppRoutes.aiSetup(_id),
        FakeAiSetupsServer(notifications: [_armed()], sizeReply: _size(taken: true)),
      );
      await _tap(tester, _undoButton);
      expect(find.text('It wasn’t in your journal.'), findsOneWidget);
      expect(_takeButton, findsOneWidget);
    });

    testWidgets('undo 409 (the setup ended) → "final" message, still taken', (tester) async {
      await _pump(
        tester,
        AppRoutes.aiSetup(_id),
        FakeAiSetupsServer(
          notifications: [_armed()],
          sizeReply: _size(taken: true),
          takes: {_id: aiTakeJson(setupId: _id)},
          setupStates: {_id: 'CLOSED'},
        ),
      );
      await _tap(tester, _undoButton);
      expect(find.text('This setup has ended, so its record is final and can’t be undone.'), findsOneWidget);
      expect(find.text('In your journal: you took this trade'), findsOneWidget);
    });

    testWidgets('an ended setup (not known as taken) → no button, no section', (tester) async {
      final server = await _pump(
        tester,
        AppRoutes.aiSetup(_id),
        FakeAiSetupsServer(notifications: [_armed(state: 'CLOSED')]),
      );
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
      expect(_takeButton, findsNothing);
      expect(find.text('In your journal: you took this trade'), findsNothing);
      expect(server.sent('GET', '/size'), isEmpty);
    });
  });

  group('AI trades I took', () {
    testWidgets('journal note, summary of the loaded page, open vs closed rows', (tester) async {
      await _pump(tester, AppRoutes.aiTrades(), FakeAiSetupsServer(trades: _threeTrades()));
      expect(find.byType(AiTradesScreen), findsOneWidget);
      expect(find.text('AI trades I took'), findsOneWidget);
      expect(
        find.text('Your personal journal of the AI setups you took, with each result. Nothing here is sent to a broker.'),
        findsOneWidget,
      );
      // summary (computed on the phone, labelled)
      expect(find.text('Trades'), findsOneWidget);
      expect(find.text('3'), findsOneWidget);
      expect(find.text('Wins'), findsOneWidget);
      expect(find.text('Losses'), findsOneWidget);
      expect(find.text('Total R'), findsOneWidget);
      expect(find.text('+0.50 R'), findsOneWidget);
      expect(find.text('Worked out on this phone from all your trades.'), findsOneWidget);
      expect(find.text('Wins, losses and total R count ended trades only.'), findsOneWidget);
      // closed rows: R + P/L; open row: pending
      expect(find.text('+1.50 R'), findsOneWidget);
      expect(find.text('−1.00 R'), findsOneWidget);
      expect(find.text('Profit / loss'), findsNWidgets(2));
      expect(find.text('+168.75 USD'), findsOneWidget);
      expect(find.text('−112.5 USD'), findsOneWidget);
      expect(find.text('The result shows when the setup ends.'), findsOneWidget);
      expect(find.text('Active'), findsOneWidget);
      expect(find.text('Closed'), findsNWidgets(2));
      expect(find.textContaining('0.25 lots'), findsNWidgets(3));
      expect(find.text('Entry'), findsNWidgets(3));
    });

    testWidgets('paging: 20 first, summary says "loaded only (20 of 25)", Show more → all 25', (tester) async {
      final server = await _pump(
        tester,
        AppRoutes.aiTrades(),
        FakeAiSetupsServer(trades: [
          for (var i = 0; i < 25; i++)
            aiTradeJson(setupId: 's$i', takenAt: kTestNow.subtract(Duration(hours: i))),
        ]),
        height: 812,
      );
      expect(find.text('Worked out on this phone from the loaded trades only (20 of 25).'), findsOneWidget);
      final more = find.byKey(const ValueKey('ai-trades-more'));
      await scrollTo(tester, more);
      await _tap(tester, more);
      expect(server.sent('GET', '/me/ai/trades').last.uri.queryParameters['offset'], '20');
      expect(more, findsNothing);
      await tester.scrollUntilVisible(find.text('Trades'), -400, scrollable: find.byType(Scrollable).first);
      await tester.pumpAndSettle();
      expect(find.text('Worked out on this phone from all your trades.'), findsOneWidget);
    });

    testWidgets('Show more failing → a calm line + Try again, the list stays', (tester) async {
      final server = await _pump(
        tester,
        AppRoutes.aiTrades(),
        FakeAiSetupsServer(trades: [for (var i = 0; i < 25; i++) aiTradeJson(setupId: 's$i')]),
        height: 812,
      );
      server.tradesReply = const FakeReply(500, {'detail': 'boom'});
      final more = find.byKey(const ValueKey('ai-trades-more'));
      await scrollTo(tester, more);
      await _tap(tester, more);
      expect(find.text('Couldn’t load more trades.'), findsOneWidget);
      expect(find.descendant(of: more, matching: find.text('Try again')), findsOneWidget);
    });

    testWidgets('empty → explains how to add one', (tester) async {
      await _pump(tester, AppRoutes.aiTrades(), FakeAiSetupsServer());
      expect(find.text('No AI trades yet'), findsOneWidget);
      expect(find.textContaining('tap “I took this trade”'), findsOneWidget);
    });

    final errors = <String, (FakeReply, String, bool)>{
      '503 feature off': (
        const FakeReply(503, {'detail': 'off'}),
        'This feature is turned off on the server right now. Try again later.',
        true,
      ),
      '401 session ended': (const FakeReply(401, {'detail': 'Not authenticated'}), 'Your session ended. Sign in again.', false),
      '403': (const FakeReply(403, {'detail': 'Forbidden'}), 'Your account can’t use AI trades.', false),
      '429 Retry-After': (
        const FakeReply(429, {'detail': 'Rate limit exceeded'}, {'Retry-After': '12'}),
        'Too many requests. Try again in 12 s.',
        true,
      ),
      '500': (const FakeReply(500, {'detail': 'boom'}), 'Your AI trades couldn’t be loaded.', true),
      'offline': (
        FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'no route')),
        'Connect to the internet to see your AI trades.',
        true,
      ),
    };
    for (final MapEntry(key: name, value: (reply, text, retry)) in errors.entries) {
      testWidgets('error state: $name', (tester) async {
        final server = await _pump(tester, AppRoutes.aiTrades(), FakeAiSetupsServer(tradesReply: reply));
        expect(find.text(text), findsOneWidget);
        expect(find.text('Try again'), retry ? findsOneWidget : findsNothing);
        expect(tester.takeException(), isNull);
        if (retry) {
          server.tradesReply = null;
          server.trades.addAll(_threeTrades());
          await _tap(tester, find.text('Try again'));
          expect(find.text('+1.50 R'), findsOneWidget);
        }
      });
    }

    testWidgets('tap a closed row → the existing setup detail, read-only "final" record', (tester) async {
      await _pump(
        tester,
        AppRoutes.aiTrades(),
        FakeAiSetupsServer(trades: _threeTrades(), setupStates: {'won-1': 'CLOSED'}),
      );
      await _tap(tester, find.text('+1.50 R'));
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
      expect(find.text('In your journal: you took this trade'), findsOneWidget);
      expect(find.text('This setup has ended, so its journal record is final.'), findsOneWidget);
      expect(find.text('+168.75 USD'), findsOneWidget);
      expect(_undoButton, findsNothing);
      expect(_takeButton, findsNothing);
      // back → the list again
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(find.byType(AiTradesScreen), findsOneWidget);
    });

    testWidgets('tap an open row → detail with Taken · Undo (known from the list, no /size needed)', (tester) async {
      await _pump(tester, AppRoutes.aiTrades(), FakeAiSetupsServer(trades: _threeTrades()));
      await _tap(tester, find.text('The result shows when the setup ends.'));
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
      expect(find.text('In your journal: you took this trade'), findsOneWidget);
      expect(_undoButton, findsOneWidget);
    });

    testWidgets('Profile branch: /profile/ai-trades and its setup detail stay inside Profile', (tester) async {
      await _pump(tester, AppRoutes.aiTrades(tab: ShellTab.profile), FakeAiSetupsServer(trades: _threeTrades()));
      expect(find.byType(AiTradesScreen), findsOneWidget);
      await _tap(tester, find.text('+1.50 R'));
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
      final config = testRouter(tester).routerDelegate.currentConfiguration;
      expect(AppRoutes.tabOf(config.uri.path), ShellTab.profile);
      expect(config.last.matchedLocation, AppRoutes.aiTradeSetup('won-1', tab: ShellTab.profile));
    });
  });

  group('Signals tab link', () {
    testWidgets('a small link under the current setup opens AI trades I took', (tester) async {
      await _pump(tester, AppRoutes.signals, FakeAiSetupsServer(notifications: [_armed()], trades: _threeTrades()));
      final link = find.byKey(const ValueKey('ai-trades-link'));
      expect(link, findsOneWidget);
      expect(find.descendant(of: link, matching: find.text('AI trades I took')), findsOneWidget);
      await _tap(tester, link);
      expect(find.byType(AiTradesScreen), findsOneWidget);
      expect(testRouter(tester).routerDelegate.currentConfiguration.last.matchedLocation, AppRoutes.aiTrades());
    });
  });

  group('EN + AR, light + dark, text scale 2.0', () {
    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('list ($locale, $theme, 2.0)', (tester) async {
          useLargeText(tester);
          await _pump(tester, AppRoutes.aiTrades(), FakeAiSetupsServer(trades: _threeTrades()),
              locale: locale, theme: theme, height: 4000);
          expect(tester.takeException(), isNull);
          expect(find.text(locale == 'ar' ? 'صفقات الذكاء الاصطناعي التي أخذتها' : 'AI trades I took'), findsOneWidget);
          expect(find.text('+1.50 R'), findsOneWidget); // Western digits in both
          if (locale == 'ar') {
            expect(Directionality.of(tester.element(find.byType(AiTradesScreen))), TextDirection.rtl);
            expect(find.text('الربح / الخسارة'), findsNWidgets(2));
          }
        });

        testWidgets('detail + sheet ($locale, $theme, 2.0)', (tester) async {
          useLargeText(tester);
          await _pump(
            tester,
            AppRoutes.aiSetup(_id),
            FakeAiSetupsServer(notifications: [_armed()], sizeReply: _size()),
            locale: locale,
            theme: theme,
            height: 5000,
          );
          expect(tester.takeException(), isNull);
          await _tap(tester, _takeButton);
          expect(tester.takeException(), isNull);
          expect(find.text(locale == 'ar' ? 'حفظ في السجل' : 'Save to my journal'), findsOneWidget);
          await _tap(tester, find.text(locale == 'ar' ? 'حفظ في السجل' : 'Save to my journal'));
          expect(tester.takeException(), isNull);
          expect(find.text(locale == 'ar' ? 'مسجّلة في سجلك: تم تسجيل أخذ هذه الصفقة' : 'In your journal: you took this trade'),
              findsOneWidget);
        });
      }
    }
  });
}
