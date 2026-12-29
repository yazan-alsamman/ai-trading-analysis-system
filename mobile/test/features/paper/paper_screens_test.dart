import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/app/router/navigator_key.dart';
import 'package:trading_app/core/format/unit_text.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/app_text_field.dart';
import 'package:trading_app/core/widgets/feedback_states.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/paper/data/paper_repository.dart';
import 'package:trading_app/features/paper/models/paper_models.dart';
import 'package:trading_app/features/paper/views/paper_screen.dart';
import 'package:trading_app/features/paper/widgets/paper_parts.dart';
import 'package:trading_app/features/paper/widgets/paper_sheets.dart';
import 'package:trading_app/features/signals/views/signals_screen.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_paper.dart';
import '../../helpers/test_app.dart';

// MOBILE-PAPER: شاشة حساب التدريب بكل حالاتها (تحميل، فاضي، خطأ + إعادة، بلا
// اتصال، 503 هادية، 401)، التذكرة (كل نوع، التحقق قبل الإرسال، خطوة "أموال
// افتراضية"، خطأ الخادم بمكانه)، السكّر والإلغاء والوقف / الهدف، الإعدادات
// (الرافعة مقفولة مع صفقة مفتوحة، إعادة الضبط مع تأكيد)، الإشعار، والمداخل
// (Signals تحت المدرّب، Profile، زر الـ Home) - فاتح / غامق، عربي / إنجليزي، خط ×2.

AppLocalizations _l10n(String code) => AppLocalizations(Locale(code));

FakePaperServer _server({bool empty = false}) => empty
    ? FakePaperServer()
    : FakePaperServer(
        account: paperAccountJson(balance: 10000, equity: 10100, unrealized: 100, marginUsed: 240, open: 1, pending: 1),
        open: [paperPositionJson(stopLoss: 2380, takeProfit: 2450)],
        pending: [paperOrderJson()],
        closed: [
          paperPositionJson(
            id: 'c1',
            side: 'sell',
            status: 'closed',
            closePrice: 2390,
            closeReason: 'take_profit',
            pnl: 97.5,
            closedAt: '2026-10-21T12:00:00Z',
          ),
        ],
      );

Future<FakePaperServer> _pump(
  WidgetTester tester, {
  FakePaperServer? server,
  Widget? home,
  String? route,
  String locale = 'en',
  String theme = 'light',
  double height = 1400,
  List<Override> overrides = const [],
}) async {
  final s = server ?? _server();
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    route != null ? TestApp(initialRoute: route) : TestApp(home: home ?? const PaperScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [paperRepositoryProvider.overrideWithValue(s), ...overrides],
  ));
  await tester.pumpAndSettle();
  return s;
}

double _goldPrice(WidgetTester tester) =>
    ProviderScope.containerOf(tester.element(find.byType(PaperScreen))).read(quoteProvider('XAU/USD'))!.price;

Future<void> _openTicket(WidgetTester tester, AppLocalizations l10n) async {
  await scrollTo(tester, find.text(l10n.paperNewOrder));
  await tester.tap(find.text(l10n.paperNewOrder));
  await tester.pumpAndSettle();
}

Future<void> _enter(WidgetTester tester, String label, String text) async {
  await tester.enterText(find.descendant(of: find.widgetWithText(AppTextField, label), matching: find.byType(TextField)), text);
  await tester.pumpAndSettle();
}

void main() {
  final en = _l10n('en');
  final ar = _l10n('ar');

  group('portfolio', () {
    for (final (locale, theme) in [('en', 'light'), ('ar', 'dark')]) {
      testWidgets('summary, virtual note, open positions, pending, history ($locale, $theme)', (tester) async {
        final l10n = _l10n(locale);
        await _pump(tester, locale: locale, theme: theme);
        expect(find.text(l10n.paperTitle), findsOneWidget);
        expect(find.text(l10n.paperVirtualNote), findsOneWidget);
        expect(find.text(l10n.paperVirtualPill), findsOneWidget);
        // نفس الرمز بالبطل والمربعات: "USD"؛ "افتراضي" بملاحظة وحدة فوق بس
        expect(find.text('USD'), findsOneWidget, reason: 'hero word = the same code as the tiles');
        expect(find.textContaining(locale == 'ar' ? 'دولار افتراضي' : 'virtual USD'), findsNothing);
        expect(find.text('10,100'), findsOneWidget, reason: 'equity, big number alone in the numeric font');
        expect(find.text(l10n.paperBalance), findsOneWidget);
        expect(find.text(l10n.paperFreeMargin), findsOneWidget);
        // المفتوحة: الربح من الخادم (ما في سعر أحدث من آخر تحميل)
        expect(find.textContaining('+100 USD'), findsWidgets);
        await tester.tap(find.text(l10n.paperTabPending(UnitText(l10n).iso('1'))));
        await tester.pumpAndSettle();
        expect(find.textContaining('2390.00'), findsWidgets);
        await tester.tap(find.text(l10n.paperTabHistory));
        await tester.pumpAndSettle();
        expect(find.textContaining(l10n.paperReasonTakeProfit), findsOneWidget);
        await scrollTo(tester, find.byType(NotAdviceNotice));
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('text scale 2.0: no overflow (ar)', (tester) async {
      useLargeText(tester);
      await _pump(tester, locale: 'ar', height: 2400);
      expect(tester.takeException(), isNull);
      await _openTicket(tester, ar);
      expect(tester.takeException(), isNull);
    });

    testWidgets('empty account: calm empty rows on every tab', (tester) async {
      await _pump(tester, server: _server(empty: true));
      expect(find.text(en.paperOpenEmpty), findsOneWidget);
      await tester.tap(find.text(en.paperTabPending('0')));
      await tester.pumpAndSettle();
      expect(find.text(en.paperPendingEmpty), findsOneWidget);
      await tester.tap(find.text(en.paperTabHistory));
      await tester.pumpAndSettle();
      expect(find.text(en.paperHistoryEmpty), findsOneWidget);
    });

    testWidgets('503: calm "turned off" message, never a crash', (tester) async {
      await _pump(tester, server: FakePaperServer.off());
      expect(find.text(en.paperUnavailableTitle), findsOneWidget);
      expect(find.text(en.paperUnavailableBody), findsOneWidget);
      expect(find.byType(ErrorState), findsNothing);
      expect(tester.takeException(), isNull);
    });

    testWidgets('offline: offline state', (tester) async {
      await _pump(tester, server: FakePaperServer()..error = const ApiException(ApiErrorKind.network));
      expect(find.text(en.paperOfflineBody), findsOneWidget);
    });

    testWidgets('error + retry loads', (tester) async {
      final server = FakePaperServer()..error = const ApiException(ApiErrorKind.server, statusCode: 500);
      await _pump(tester, server: server);
      expect(find.text(en.paperLoadFailed), findsOneWidget);
      server.error = null;
      await tester.tap(find.text(en.tryAgain));
      await tester.pumpAndSettle();
      expect(find.text(en.paperOpenEmpty), findsOneWidget);
    });

    testWidgets('401: session text, no retry', (tester) async {
      await _pump(tester, server: FakePaperServer()..error = const ApiException(ApiErrorKind.unauthorized, statusCode: 401));
      expect(find.text(en.paperErrSession), findsOneWidget);
      expect(find.text(en.tryAgain), findsNothing);
    });

    testWidgets('loading skeleton first', (tester) async {
      final server = _server()..hold = Completer<void>();
      await tester.pumpWidget(const SizedBox());
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(home: PaperScreen()),
        overrides: [paperRepositoryProvider.overrideWithValue(server)],
      ));
      await tester.pump();
      expect(find.byType(Skeleton), findsWidgets);
      server.hold!.complete();
      await tester.pumpAndSettle();
      expect(find.byType(Skeleton), findsNothing);
      expect(find.text(en.paperVirtualNote), findsOneWidget);
    });

    testWidgets('a newer live price moves the open P/L and the equity; an older one keeps the server value', (tester) async {
      Quote quote(DateTime time) => Quote(symbol: 'XAU/USD', price: 2425, reference: 2400, time: time);
      await _pump(tester, overrides: [quoteProvider.overrideWith((ref, symbol) => quote(kTestNow.add(const Duration(seconds: 5))))]);
      // (2425 − 2400) × 0.1 × 100 = +250؛ الحقوق 10,000 + 250
      expect(find.textContaining('+250 USD'), findsWidgets);
      expect(find.text('10,250'), findsOneWidget);
      await _pump(tester, overrides: [quoteProvider.overrideWith((ref, symbol) => quote(kTestNow.subtract(const Duration(minutes: 1))))]);
      expect(find.textContaining('+100 USD'), findsWidgets);
      expect(find.text('10,100'), findsOneWidget);
    });
  });

  group('order ticket', () {
    testWidgets('market buy: review step says virtual money, then places and refreshes', (tester) async {
      final server = await _pump(tester);
      await _openTicket(tester, en);
      expect(find.text(en.paperTicketTitle), findsOneWidget);
      expect(find.textContaining(en.paperCurrentPrice('').trim()), findsOneWidget);
      expect(find.textContaining('Required margin'), findsOneWidget);
      await tester.tap(find.text(en.paperReview));
      await tester.pumpAndSettle();
      expect(find.text(en.paperConfirmVirtual), findsOneWidget);
      expect(server.placed, isEmpty, reason: 'nothing is sent before the confirm step');
      await tester.tap(find.text(en.paperConfirmBuy));
      await tester.pumpAndSettle();
      expect(server.placed.single.type, PaperOrderType.market);
      expect(server.placed.single.side, PaperSide.buy);
      expect(server.placed.single.lots, 0.01);
      expect(find.text(en.paperOrderFilled), findsOneWidget);
      expect(find.text(en.paperTabOpen('2')), findsOneWidget);
    });

    testWidgets('lots stepper and range check', (tester) async {
      final server = await _pump(tester);
      await _openTicket(tester, en);
      await tester.tap(find.byTooltip(en.paperLotsMore));
      await tester.pumpAndSettle();
      expect(find.widgetWithText(TextField, '0.02'), findsOneWidget);
      await _enter(tester, en.paperLots, '0.015');
      expect(find.text(en.paperErrLotsStep('0.01')), findsOneWidget);
      await tester.tap(find.text(en.paperReview));
      await tester.pumpAndSettle();
      expect(find.text(en.paperConfirmVirtual), findsNothing);
      expect(server.placed, isEmpty);
    });

    for (final (sideLabel, typeLabel, wrongAbove) in [
      ('Buy', 'Limit', true),
      ('Sell', 'Limit', false),
      ('Buy', 'Stop', false),
      ('Sell', 'Stop', true),
    ]) {
      testWidgets('$sideLabel $typeLabel: wrong side blocked, right side placed as pending', (tester) async {
        final server = await _pump(tester);
        final price = _goldPrice(tester);
        await _openTicket(tester, en);
        await tester.tap(find.text(sideLabel).last);
        await tester.tap(find.text(typeLabel == 'Limit' ? en.paperTypeLimit : en.paperTypeStop));
        await tester.pumpAndSettle();
        final wrong = wrongAbove ? price + 10 : price - 10;
        final right = wrongAbove ? price - 10 : price + 10;
        await _enter(tester, en.paperPrice, wrong.toStringAsFixed(2));
        await tester.tap(find.text(en.paperReview));
        await tester.pumpAndSettle();
        expect(find.text(en.paperConfirmVirtual), findsNothing);
        expect(server.placed, isEmpty);
        await _enter(tester, en.paperPrice, right.toStringAsFixed(2));
        await tester.tap(find.text(en.paperReview));
        await tester.pumpAndSettle();
        await tester.tap(find.text(sideLabel == 'Buy' ? en.paperConfirmBuy : en.paperConfirmSell));
        await tester.pumpAndSettle();
        final placed = server.placed.single;
        expect(placed.type, typeLabel == 'Limit' ? PaperOrderType.limit : PaperOrderType.stop);
        expect(placed.price, closeTo(right, 0.005));
        expect(find.text(en.paperOrderPlaced), findsOneWidget);
      });
    }

    testWidgets('stop loss on the wrong side is shown under its field', (tester) async {
      final server = await _pump(tester);
      final price = _goldPrice(tester);
      await _openTicket(tester, en);
      await _enter(tester, en.paperStopLossOptional, (price + 20).toStringAsFixed(2));
      await tester.tap(find.text(en.paperReview));
      await tester.pumpAndSettle();
      expect(find.text(en.paperErrStopBelow), findsOneWidget);
      expect(server.placed, isEmpty);
    });

    for (final (code, text) in [
      ('market_closed', en.paperErrMarketClosed),
      ('insufficient_margin', en.paperErrInsufficientMargin),
      ('invalid_price', en.paperErrInvalidPrice),
      ('unsupported_currency', en.paperErrNotTradable),
    ]) {
      testWidgets('server $code is shown in the ticket (it stays open)', (tester) async {
        final server = await _pump(tester);
        server.actionError = ApiException(
          code == 'market_closed' ? ApiErrorKind.conflict : ApiErrorKind.validation,
          statusCode: code == 'market_closed' ? 409 : 422,
          code: code,
        );
        await _openTicket(tester, en);
        await tester.tap(find.text(en.paperReview));
        await tester.pumpAndSettle();
        await tester.tap(find.text(en.paperConfirmBuy));
        await tester.pumpAndSettle();
        expect(find.text(text), findsWidgets);
        expect(find.text(en.paperTicketTitle), findsOneWidget);
      });
    }
  });

  group('actions', () {
    testWidgets('close a position after confirm', (tester) async {
      final server = await _pump(tester);
      await tester.tap(find.textContaining(en.paperEntryAt('2400.00')));
      await tester.pumpAndSettle();
      await scrollTo(tester, find.text(en.paperClosePosition).last);
      await tester.tap(find.text(en.paperClosePosition).last);
      await tester.pumpAndSettle();
      expect(find.text(en.paperCloseBody), findsOneWidget);
      await tester.tap(find.text(en.paperClosePosition).last);
      await tester.pumpAndSettle();
      expect(server.calls, ['close:pos-1']);
      expect(find.text(en.paperClosed), findsOneWidget);
      expect(find.text(en.paperOpenEmpty), findsOneWidget);
    });

    testWidgets('close fails with market_closed: text in the sheet', (tester) async {
      final server = await _pump(tester);
      server.actionError = const ApiException(ApiErrorKind.conflict, statusCode: 409, code: 'market_closed');
      await tester.tap(find.textContaining(en.paperEntryAt('2400.00')));
      await tester.pumpAndSettle();
      await scrollTo(tester, find.text(en.paperClosePosition).last);
      await tester.tap(find.text(en.paperClosePosition).last);
      await tester.pumpAndSettle();
      await tester.tap(find.text(en.paperClosePosition).last);
      await tester.pumpAndSettle();
      expect(find.text(en.paperErrMarketClosed), findsOneWidget);
    });

    testWidgets('edit SL / TP (empty removes)', (tester) async {
      final server = await _pump(tester);
      await tester.tap(find.textContaining(en.paperEntryAt('2400.00')));
      await tester.pumpAndSettle();
      await _enter(tester, en.paperStopLoss, '2385');
      await _enter(tester, en.paperTakeProfit, '');
      await scrollTo(tester, find.text(en.paperSaveLevels));
      await tester.tap(find.text(en.paperSaveLevels));
      await tester.pumpAndSettle();
      expect(server.calls, ['levels:pos-1:2385.0:null']);
      expect(find.text(en.paperLevelsSaved), findsOneWidget);
    });

    testWidgets('cancel a pending order; not_pending is explained', (tester) async {
      final server = await _pump(tester);
      await tester.tap(find.text(en.paperTabPending('1')));
      await tester.pumpAndSettle();
      await tester.tap(find.textContaining(en.paperTypeLimit));
      await tester.pumpAndSettle();
      server.actionError = const ApiException(ApiErrorKind.conflict, statusCode: 409, code: 'not_pending');
      await tester.tap(find.text(en.paperCancelOrder).last);
      await tester.pumpAndSettle();
      await tester.tap(find.text(en.paperCancelOrder).last);
      await tester.pumpAndSettle();
      expect(find.text(en.paperErrNotPending), findsOneWidget);
      server.actionError = null;
      await tester.tap(find.text(en.paperCancelOrder).last);
      await tester.pumpAndSettle();
      await tester.tap(find.text(en.paperCancelOrder).last);
      await tester.pumpAndSettle();
      expect(server.calls.last, 'cancel:ord-1');
      expect(find.text(en.paperCancelled), findsOneWidget);
      expect(find.text(en.paperPendingEmpty), findsOneWidget);
    });

    testWidgets('settings: leverage locked with an open trade; reset after confirm', (tester) async {
      final server = await _pump(tester);
      await tester.tap(find.byTooltip(en.paperSettings));
      await tester.pumpAndSettle();
      expect(find.text(en.paperLeverageLocked), findsOneWidget);
      await tester.tap(find.text('1:50'));
      await tester.pumpAndSettle();
      expect(server.calls, isEmpty);
      await _enter(tester, en.paperStartBalance, '50');
      await tester.tap(find.text(en.paperReset).last);
      await tester.pumpAndSettle();
      expect(find.text(en.paperErrBalanceRange), findsOneWidget);
      await _enter(tester, en.paperStartBalance, '5000');
      await tester.tap(find.text(en.paperReset).last);
      await tester.pumpAndSettle();
      expect(find.text(en.paperResetBody), findsOneWidget);
      await tester.tap(find.text(en.paperReset).last);
      await tester.pumpAndSettle();
      expect(server.calls, ['reset:5000.0']);
      expect(find.text(en.paperResetDone), findsOneWidget);
      expect(find.text('5,000'), findsOneWidget);
    });

    testWidgets('settings: leverage changes when nothing is open', (tester) async {
      final server = await _pump(tester, server: _server(empty: true));
      await tester.tap(find.byTooltip(en.paperSettings));
      await tester.pumpAndSettle();
      expect(find.text(en.paperLeverageHint), findsOneWidget);
      await tester.tap(find.text('1:50'));
      await tester.pumpAndSettle();
      expect(server.calls, ['leverage:50']);
      expect(find.text(en.paperLeverageSaved), findsOneWidget);
    });
  });

  group('paper_trade deep link', () {
    testWidgets('position → its sheet', (tester) async {
      await _pump(tester, home: const PaperScreen(focusPositionId: 'pos-1'));
      expect(find.text(en.paperEditLevels), findsOneWidget);
    });

    testWidgets('closed position (stop loss) → history sheet', (tester) async {
      await _pump(tester, home: const PaperScreen(focusPositionId: 'c1'));
      expect(find.text(en.paperClosedBy), findsOneWidget);
    });

    testWidgets('rejected order (not in the lists) → fetched and shown with its reason', (tester) async {
      final server = _server()
        ..otherOrders.add(paperOrderJson(id: 'rej', status: 'rejected', rejectReason: 'insufficient_margin'));
      await _pump(tester, server: server, home: const PaperScreen(focusOrderId: 'rej'));
      expect(find.text(en.paperStatusRejected), findsOneWidget);
      expect(find.text(en.paperErrInsufficientMargin), findsOneWidget);
    });

    testWidgets('gone (after a reset) → calm snackbar', (tester) async {
      await _pump(tester, home: const PaperScreen(focusPositionId: 'nope'));
      expect(find.text(en.paperFocusMissing), findsOneWidget);
    });
  });

  group('entries', () {
    testWidgets('Signals: card below the coach card when on; hidden when off (503)', (tester) async {
      await _pump(tester, home: const SignalsScreen());
      await scrollTo(tester, find.byType(PracticeAccountLink));
      expect(find.text(en.paperTitle), findsOneWidget);
      expect(find.text(en.paperLinkHint), findsOneWidget);

      await _pump(tester, server: FakePaperServer.off(), home: const SignalsScreen());
      expect(find.byType(PracticeAccountLink), findsNothing);
    });

    testWidgets('Signals card opens the practice account', (tester) async {
      await tester.pumpWidget(const SizedBox());
      usePhoneSize(tester, height: 1400);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: '/signals'),
        overrides: [paperRepositoryProvider.overrideWithValue(_server())],
      ));
      await tester.pumpAndSettle();
      await scrollTo(tester, find.byType(PracticeAccountLink));
      await tester.tap(find.byType(PracticeAccountLink));
      await tester.pumpAndSettle();
      expect(find.byType(PaperScreen), findsOneWidget);
      expect(find.text(en.paperVirtualNote), findsOneWidget);
    });

    testWidgets('Profile tile; Home practice button beside Set alert', (tester) async {
      await tester.pumpWidget(const SizedBox());
      usePhoneSize(tester, height: 1400);
      await tester.pumpWidget(await testScope(
        const TestApp(initialRoute: '/profile'),
        overrides: [paperRepositoryProvider.overrideWithValue(_server())],
      ));
      await tester.pumpAndSettle();
      expect(find.text(en.paperTitle), findsOneWidget);

      await tester.pumpWidget(const SizedBox());
      await tester.pumpWidget(await testScope(
        const TestApp(),
        overrides: [paperRepositoryProvider.overrideWithValue(_server())],
      ));
      await tester.pumpAndSettle();
      expect(find.byTooltip(en.paperHomeOrder), findsOneWidget);
      expect(find.byTooltip(en.setAlert), findsOneWidget);
      await tester.tap(find.byTooltip(en.paperHomeOrder));
      await tester.pumpAndSettle();
      expect(find.text(en.paperTicketTitle), findsOneWidget);
      expect(find.text(en.paperVirtualNote), findsOneWidget);
    });

    testWidgets('Home: no practice button when the server turns it off', (tester) async {
      await tester.pumpWidget(const SizedBox());
      usePhoneSize(tester, height: 1400);
      await tester.pumpWidget(await testScope(const TestApp()));
      await tester.pumpAndSettle();
      expect(find.byTooltip(en.paperHomeOrder), findsNothing);
      expect(find.byTooltip(en.setAlert), findsOneWidget);
    });
  });
  // ── بعد تجربة الهاتف: الأوراق فوق شريط التنقّل، الزر مثبّت، «إلغاء»، الرافعة، العملة
  group('phone-test fixes', () {
    const close = ValueKey('paper-sheet-close');
    const review = ValueKey('paper-ticket-review');

    /// الزر كامل ضمن الشاشة، فوق [bottom]، والضغطة بتوصله هو (مش لشريط التنقّل)
    void expectReachable(WidgetTester tester, Finder finder, {required double bottom}) {
      final rect = tester.getRect(finder);
      expect(rect.top, greaterThanOrEqualTo(0));
      expect(rect.bottom, lessThanOrEqualTo(bottom + 0.01));
      expect(finder.hitTestable(), findsOneWidget);
    }

    for (final locale in ['en', 'ar']) {
      testWidgets('ticket over the bottom nav bar: «Review order» visible and tappable without scrolling ($locale)',
          (tester) async {
        final l10n = _l10n(locale);
        await _pump(tester, route: '/signals/paper', locale: locale, height: 812);
        expect(find.byType(NavigationBar), findsOneWidget, reason: 'the shell nav bar is on screen');
        await _openTicket(tester, l10n);
        // فوق الشريط: على الـ navigator الجذري، والشريط ما بيستقبل ضغطة وهي مفتوحة
        expect(Navigator.of(tester.element(find.byKey(review))), same(appNavigatorKey.currentState));
        expect(find.byType(NavigationBar).hitTestable(), findsNothing);
        expectReachable(tester, find.byKey(review), bottom: 812);
        expect(find.byKey(close), findsOneWidget);
        expect(find.text(l10n.cancel), findsWidgets);
        await tester.tap(find.byKey(review));
        await tester.pumpAndSettle();
        expect(find.text(l10n.paperConfirmTitle), findsOneWidget);
        expectReachable(tester, find.text(l10n.paperConfirmBuy), bottom: 812);
        expect(find.byKey(close), findsOneWidget, reason: 'close also on the review step');
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('keyboard open: the pinned button stays above it and tappable', (tester) async {
      await _pump(tester, route: '/signals/paper', height: 812);
      await _openTicket(tester, en);
      await tester.tap(find.descendant(of: find.widgetWithText(AppTextField, en.paperLots), matching: find.byType(TextField)));
      tester.view.viewInsets = const FakeViewPadding(bottom: 320);
      addTearDown(tester.view.resetViewInsets);
      await tester.pumpAndSettle();
      expectReachable(tester, find.byKey(review), bottom: 812 - 320);
      expectReachable(tester, find.byKey(close), bottom: 812 - 320);
      await tester.tap(find.byKey(review));
      await tester.pumpAndSettle();
      expect(find.text(en.paperConfirmTitle), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('keyboard open at text scale 2.0 (ar): button still reachable, no overflow', (tester) async {
      useLargeText(tester);
      await _pump(tester, route: '/signals/paper', locale: 'ar', height: 812);
      await _openTicket(tester, ar);
      tester.view.viewInsets = const FakeViewPadding(bottom: 320);
      addTearDown(tester.view.resetViewInsets);
      await tester.pumpAndSettle();
      expectReachable(tester, find.byKey(review), bottom: 812 - 320);
      expect(tester.takeException(), isNull);
    });

    testWidgets('every sheet has a visible close action that closes it', (tester) async {
      final closeLabel = const DefaultMaterialLocalizations().closeButtonLabel;
      await _pump(tester, route: '/signals/paper', height: 1400);

      Future<void> closeSheet(String label, Finder sheetMarker) async {
        expect(sheetMarker, findsWidgets);
        final button = find.byKey(close);
        expect(Navigator.of(tester.element(button)), same(appNavigatorKey.currentState), reason: 'root navigator');
        expectReachable(tester, button, bottom: 1400);
        expect(find.descendant(of: button, matching: find.text(label)), findsOneWidget);
        await tester.tap(button);
        await tester.pumpAndSettle();
        expect(button, findsNothing);
      }

      // التذكرة (خطوة الإدخال وخطوة المراجعة)
      await _openTicket(tester, en);
      await closeSheet(en.cancel, find.text(en.paperTicketTitle));
      await _openTicket(tester, en);
      await tester.tap(find.byKey(review));
      await tester.pumpAndSettle();
      await closeSheet(en.cancel, find.text(en.paperConfirmTitle));
      // صفقة مفتوحة (وقف / هدف + سكّر)
      await tester.tap(find.textContaining(en.paperEntryAt('2400.00')));
      await tester.pumpAndSettle();
      await closeSheet(en.cancel, find.text(en.paperEditLevels));
      // أمر معلّق: «Close» (مش «Cancel» جنب «Cancel order»)
      await tester.tap(find.text(en.paperTabPending('1')));
      await tester.pumpAndSettle();
      await tester.tap(find.textContaining(en.paperTypeLimit));
      await tester.pumpAndSettle();
      await closeSheet(closeLabel, find.text(en.paperCancelOrder));
      // صفقة مسكّرة (عرض بس)
      await tester.tap(find.text(en.paperTabHistory));
      await tester.pumpAndSettle();
      await tester.tap(find.textContaining(en.paperReasonTakeProfit));
      await tester.pumpAndSettle();
      await closeSheet(closeLabel, find.text(en.paperClosedBy));
      // الإعدادات (الرافعة + إعادة الضبط)
      await tester.tap(find.byTooltip(en.paperSettings));
      await tester.pumpAndSettle();
      expectReachable(tester, find.text(en.paperReset).last, bottom: 1400);
      await closeSheet(en.cancel, find.text(en.paperLeverage));
      expect(tester.takeException(), isNull);
    });

    testWidgets('confirm dialogs (close position, reset) open above the nav bar with Cancel', (tester) async {
      await _pump(tester, route: '/signals/paper', height: 1400);
      await tester.tap(find.textContaining(en.paperEntryAt('2400.00')));
      await tester.pumpAndSettle();
      await tester.tap(find.text(en.paperClosePosition));
      await tester.pumpAndSettle();
      expect(find.byType(AlertDialog), findsOneWidget);
      expectReachable(tester, find.descendant(of: find.byType(AlertDialog), matching: find.text(en.cancel)), bottom: 1400);
      await tester.tap(find.descendant(of: find.byType(AlertDialog), matching: find.text(en.cancel)));
      await tester.pumpAndSettle();
      expect(find.byType(AlertDialog), findsNothing);
      expect(find.text(en.paperEditLevels), findsOneWidget, reason: 'cancel keeps the sheet');
    });

    for (final scale in [1.0, 2.0]) {
      testWidgets('leverage chips show the whole ratio, LTR, in RTL at text scale $scale', (tester) async {
        if (scale != 1.0) useLargeText(tester, scale: scale);
        await _pump(tester, server: _server(empty: true), locale: 'ar');
        await tester.tap(find.byTooltip(ar.paperSettings));
        await tester.pumpAndSettle();
        for (final v in kPaperLeverages) {
          final chip = find.byKey(ValueKey('paper-leverage-$v'));
          expect(chip, findsOneWidget);
          final label = find.descendant(of: chip, matching: find.text('1:$v'));
          expect(label, findsOneWidget, reason: 'plain "1:$v" (no isolate marks in the numeric font)');
          final paragraph = tester.renderObject<RenderParagraph>(find.descendant(of: label, matching: find.byType(RichText)));
          expect(paragraph.textDirection, TextDirection.ltr);
          expect(paragraph.didExceedMaxLines, isFalse);
          expect(paragraph.size.width, greaterThanOrEqualTo(paragraph.getMaxIntrinsicWidth(double.infinity) - 0.01),
              reason: '1:$v is not clipped');
          final rect = tester.getRect(chip);
          expect(rect.left, greaterThanOrEqualTo(0));
          expect(rect.right, lessThanOrEqualTo(375));
          // التسمية جوّا الشريحة بالكامل
          final text = tester.getRect(label);
          expect(text.left, greaterThanOrEqualTo(rect.left));
          expect(text.right, lessThanOrEqualTo(rect.right));
        }
        expect(tester.takeException(), isNull);
      });
    }

    for (final locale in ['en', 'ar']) {
      testWidgets('currency: USD on hero, tiles, ticket and review; one virtual note on top ($locale)', (tester) async {
        final l10n = _l10n(locale);
        await _pump(tester, locale: locale);
        expect(find.text(l10n.paperVirtualNote), findsOneWidget);
        expect(find.text('USD'), findsOneWidget, reason: 'hero');
        expect(find.textContaining('10,000 USD'), findsWidgets, reason: 'balance tile');
        await _openTicket(tester, l10n);
        final preview = find.textContaining('≈');
        expect(preview, findsOneWidget);
        final previewText = tester.widget<Text>(preview).data!;
        expect(previewText, contains('USD'));
        if (locale == 'ar') expect(previewText, isNot(contains('دولار')));
        await tester.tap(find.byKey(review));
        await tester.pumpAndSettle();
        expect(find.textContaining('USD'), findsWidgets, reason: 'margin on the review step');
        expect(find.textContaining(locale == 'ar' ? 'دولار افتراضي' : 'virtual USD'), findsNothing);
      });
    }
  });
}
