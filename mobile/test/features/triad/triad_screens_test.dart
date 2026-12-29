import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_context.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/feedback_states.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/features/signals/views/signals_screen.dart';
import 'package:trading_app/features/triad/data/triad_repository.dart';
import 'package:trading_app/features/triad/views/triad_screen.dart';
import 'package:trading_app/features/triad/views/triad_setup_screen.dart';
import 'package:trading_app/features/triad/widgets/triad_parts.dart';
import 'package:trading_app/features/triad/widgets/triad_section.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_triad.dart';
import '../../helpers/test_app.dart';

// MOBILE-TRIAD: قسم Signals (ظاهر / مخفي على 403 / مطفي / متأخر)، شاشة الصفقات
// (المفتوحة، المغلقة مع الملخص والمصدر، كل حالة)، التفاصيل، بالعربي والغامق وخط ×2.
// kTestNow = 2026-10-21 14:05 UTC.

AppLocalizations _l10n(String code) => AppLocalizations(Locale(code));

/// الرقم مع وحدته بمسافة ما بتنكسر (متل الشاشة)
String _nb(String text) => text.replaceAll(' ', kNbsp);

Future<FakeTriadRepository> _pump(
  WidgetTester tester,
  Widget home, {
  FakeTriadRepository? repo,
  String locale = 'en',
  String theme = 'light',
  double height = 1400,
}) async {
  final server = repo ?? FakeTriadRepository(open: [triadSetupJson()]);
  await tester.pumpWidget(const SizedBox());
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(home: home),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [triadRepositoryProvider.overrideWithValue(server)],
  ));
  await tester.pumpAndSettle();
  return server;
}

Future<void> _scrollThrough(WidgetTester tester) async {
  final pos = tester.state<ScrollableState>(find.byType(Scrollable).last).position;
  pos.jumpTo(0);
  await tester.pump();
  while (pos.pixels < pos.maxScrollExtent) {
    pos.jumpTo((pos.pixels + 200).clamp(0, pos.maxScrollExtent));
    await tester.pump();
    expect(tester.takeException(), isNull);
  }
  await tester.pumpAndSettle();
}

List<Map<String, Object?>> _closedDemo() => [
      triadSetupJson(id: 'c1', state: 'closed', withPaper: true),
      triadSetupJson(id: 'c2', brain: 'SWARM', side: 'sell', state: 'closed', r: -1.0, exitReason: 'sl'),
    ];

void main() {
  final en = _l10n('en');
  final ar = _l10n('ar');

  group('Signals tab section', () {
    testWidgets('live: the TRIAD card sits at the end, just above the not-advice note, and opens the screen', (tester) async {
      await _pump(tester, const SignalsScreen(), height: 4000);
      expect(find.byType(TriadLink), findsOneWidget);
      expect(find.text(en.triadLinkTitle), findsOneWidget);
      expect(find.textContaining(en.triadLive), findsOneWidget);
      expect(find.textContaining(en.triadOpenCount('2')), findsOneWidget);
      final card = tester.getTopLeft(find.byType(TriadLink)).dy;
      final notice = tester.getTopLeft(find.byType(NotAdviceNotice)).dy;
      expect(card, lessThan(notice));
      await tester.tap(find.text(en.triadLinkTitle));
      await tester.pumpAndSettle();
      expect(find.byType(TriadScreen), findsOneWidget);
    });

    testWidgets('403 from /triad/status hides the section', (tester) async {
      await _pump(tester, const SignalsScreen(), repo: FakeTriadRepository.forbidden(), height: 4000);
      expect(find.byType(TriadLink), findsNothing);
      expect(find.byType(NotAdviceNotice), findsOneWidget);
    });

    testWidgets('TRIAD off on the server: calm "not available" line', (tester) async {
      await _pump(tester, const SignalsScreen(),
          repo: FakeTriadRepository(status: triadStatusJson(enabled: false, noServices: true, openSetups: 0)), height: 4000);
      expect(find.text(en.triadOff), findsOneWidget);
      expect(find.byType(ErrorState), findsNothing);
    });

    testWidgets('stale: "no update since" with the local time', (tester) async {
      await _pump(tester, const SignalsScreen(), repo: FakeTriadRepository(status: triadStatusJson(stale: true)), height: 4000);
      expect(find.textContaining('No update since'), findsOneWidget);
    });

    testWidgets('status offline: card stays with a calm line', (tester) async {
      final repo = FakeTriadRepository()..statusError = const ApiException(ApiErrorKind.network);
      await _pump(tester, const SignalsScreen(), repo: repo, height: 4000);
      expect(find.text(en.triadStatusUnknown), findsOneWidget);
    });
  });

  group('TRIAD screen: open', () {
    testWidgets('card: model, direction, state, levels, time left; opens the detail', (tester) async {
      await _pump(tester, const TriadScreen(),
          repo: FakeTriadRepository(open: [triadSetupJson(), triadSetupJson(id: 'o2', state: 'open', brain: 'SWARM', tp: 2670)]));
      expect(find.text('TREND'), findsOneWidget);
      expect(find.text('SWARM'), findsOneWidget);
      expect(find.text(en.triadStateSignalled), findsOneWidget);
      expect(find.text(en.triadStateOpen), findsOneWidget);
      expect(find.text(en.triadSignalPrice), findsOneWidget);
      expect(find.text(en.triadEntry), findsOneWidget);
      expect(find.text('2,650.50'), findsOneWidget);
      expect(find.text('2,644.30'), findsOneWidget);
      expect(find.text('2,670.00'), findsOneWidget);
      expect(find.text(en.triadNoValue), findsOneWidget, reason: 'the signal has no target');
      expect(find.textContaining(en.triadTimeLeft('2 h 15 min')), findsNWidgets(2));
      expect(find.byType(NotAdviceNotice), findsOneWidget);
      expect(find.text(en.triadAdvisory), findsOneWidget);

      await tester.tap(find.text('TREND'));
      await tester.pumpAndSettle();
      expect(find.byType(TriadSetupScreen), findsOneWidget);
      expect(find.text(en.triadNoTargetNote), findsOneWidget);
    });

    testWidgets('expired signal: "Expired" and "Time stop passed"', (tester) async {
      await _pump(tester, const TriadScreen(),
          repo: FakeTriadRepository(open: [triadSetupJson(expired: true, exitUtc: '2026-10-21T13:00:00Z')]));
      expect(find.text(en.triadStateExpired), findsOneWidget);
      expect(find.textContaining(en.triadTimeStopPassed), findsOneWidget);
    });

    testWidgets('empty, and off on the server', (tester) async {
      await _pump(tester, const TriadScreen(), repo: FakeTriadRepository());
      expect(find.text(en.triadOpenEmptyTitle), findsOneWidget);

      await _pump(tester, const TriadScreen(),
          repo: FakeTriadRepository(status: triadStatusJson(enabled: false, noServices: true)));
      expect(find.text(en.triadOffTitle), findsOneWidget);
    });

    for (final (name, error, expectText) in [
      ('offline', const ApiException(ApiErrorKind.network), 'offline'),
      ('403', const ApiException(ApiErrorKind.forbidden, statusCode: 403), 'forbidden'),
      ('503', const ApiException(ApiErrorKind.server, statusCode: 503), 'off'),
      ('429', const ApiException(ApiErrorKind.rateLimited, statusCode: 429, retryAfter: Duration(seconds: 30)), 'rate'),
    ]) {
      testWidgets('$name: calm state, never a red screen', (tester) async {
        final repo = FakeTriadRepository()..openError = error;
        await _pump(tester, const TriadScreen(), repo: repo);
        final text = switch (expectText) {
          'offline' => en.triadOfflineBody,
          'forbidden' => en.triadForbiddenTitle,
          'off' => en.triadOffTitle,
          _ => en.apiErrRateLimitedIn(30),
        };
        expect(find.text(text), findsOneWidget);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('500 → error with Try again that reloads', (tester) async {
      final repo = FakeTriadRepository(open: [triadSetupJson()])..openError = const ApiException(ApiErrorKind.server, statusCode: 500);
      await _pump(tester, const TriadScreen(), repo: repo);
      expect(find.byType(ErrorState), findsOneWidget);
      repo.openError = null;
      await tester.tap(find.text(en.tryAgain));
      await tester.pumpAndSettle();
      expect(find.text('TREND'), findsOneWidget);
    });
  });

  group('TRIAD screen: closed', () {
    testWidgets('summary + R rows, default source demo account, switch to paper and all', (tester) async {
      final repo = FakeTriadRepository(
        closed: {
          'demo_account': _closedDemo(),
          'paper': [triadSetupJson(id: 'p1', state: 'closed', source: 'paper', r: 0.8)],
          'all': [..._closedDemo(), triadSetupJson(id: 'p1', state: 'closed', source: 'paper', r: 0.8)],
        },
        summary: triadSummaryJson(),
      );
      await _pump(tester, const TriadScreen(), repo: repo);
      expect(repo.closedSources, isEmpty, reason: 'closed loads only when opened');
      await tester.tap(find.text(en.triadTabClosed));
      await tester.pumpAndSettle();

      expect(repo.closedSources, ['demo_account']);
      expect(find.text(en.triadSourceDemoHelp), findsOneWidget);
      expect(find.text(en.triadSummaryTitle), findsOneWidget);
      expect(find.text('3'), findsOneWidget);
      expect(find.text(_nb('2 / 1')), findsOneWidget);
      expect(find.text(_nb('+1.60 R')), findsOneWidget);
      expect(find.text(_nb('+0.53 R')), findsOneWidget);
      expect(find.text(_nb('+101.5 USD')), findsOneWidget);
      expect(find.text(en.triadProfitDemo), findsOneWidget);
      expect(find.text(_nb('+1.30 R')), findsOneWidget);
      expect(find.text(_nb('−1.00 R')), findsOneWidget);
      expect(find.textContaining(en.triadExitStop), findsOneWidget);

      await tester.tap(find.widgetWithText(ChoiceChip, en.triadSourcePaper));
      await tester.pumpAndSettle();
      expect(repo.closedSources.last, 'paper');
      expect(find.text(en.triadSourcePaperHelp), findsOneWidget);
      expect(find.text(_nb('+0.80 R')), findsOneWidget);

      await tester.tap(find.widgetWithText(ChoiceChip, en.triadSourceAll));
      await tester.pumpAndSettle();
      expect(repo.closedSources.last, 'all');
      expect(find.text(en.triadSourceAllHelp), findsOneWidget);
      // كل صفقة بتقول مصدرها
      expect(find.widgetWithText(TriadSourcePill, en.triadSourceDemo), findsNWidgets(2));
      expect(find.widgetWithText(TriadSourcePill, en.triadSourcePaper), findsOneWidget);
    });

    testWidgets('closed empty', (tester) async {
      await _pump(tester, const TriadScreen(), repo: FakeTriadRepository(summary: triadSummaryJson(trades: 0, wins: 0, losses: 0, totalR: 0, meanR: null, profitUsd: 0)));
      await tester.tap(find.text(en.triadTabClosed));
      await tester.pumpAndSettle();
      expect(find.text(en.triadClosedEmptyTitle), findsOneWidget);
    });
  });

  group('detail', () {
    testWidgets('closed on the demo account with a paper result', (tester) async {
      final repo = FakeTriadRepository(closed: {'demo_account': _closedDemo()});
      await _pump(tester, const TriadSetupScreen(setupId: 'c1'), repo: repo);
      expect(repo.setupIds, ['c1']);
      expect(find.text(en.triadResult), findsOneWidget);
      expect(find.text(en.triadPaperResult), findsOneWidget);
      // R والسبب بالكرت الرئيسي بس (مش مكررين بكرت النتيجة)، والورقي إلو R تبعه
      expect(find.text(_nb('+1.30 R')), findsOneWidget);
      expect(find.text(_nb('+1.20 R')), findsOneWidget);
      expect(find.text(_nb('+83 USD')), findsOneWidget);
      expect(find.text(en.triadProfitDemo), findsOneWidget);
      expect(find.text(en.triadTimeline), findsOneWidget);
      await _scrollThrough(tester);
      expect(find.byType(NotAdviceNotice), findsOneWidget);
    });

    testWidgets('404 → calm not found', (tester) async {
      await _pump(tester, const TriadSetupScreen(setupId: 'missing'), repo: FakeTriadRepository());
      expect(find.text(en.triadNotFoundTitle), findsOneWidget);
      expect(find.text(en.tryAgain), findsNothing);
    });
  });

  group('Arabic, dark, text scale 2.0', () {
    for (final theme in ['light', 'dark']) {
      testWidgets('open + closed + detail ($theme, ar, ×2) without overflow', (tester) async {
        useLargeText(tester);
        final repo = FakeTriadRepository(
          open: [triadSetupJson(), triadSetupJson(id: 'o2', state: 'open', side: 'sell', brain: 'LEVELS')],
          closed: {'demo_account': _closedDemo()},
          status: triadStatusJson(stale: true),
        );
        await _pump(tester, const TriadScreen(), repo: repo, locale: 'ar', theme: theme, height: 900);
        expect(find.text(ar.triadTabOpen), findsOneWidget);
        expect(find.textContaining('لم يصل تحديث منذ'), findsOneWidget);
        await _scrollThrough(tester);
        await tester.tap(find.text(ar.triadTabClosed));
        await tester.pumpAndSettle();
        expect(find.text(ar.triadSourceDemoHelp), findsOneWidget);
        await _scrollThrough(tester);

        await _pump(tester, const TriadSetupScreen(setupId: 'c1'), repo: repo, locale: 'ar', theme: theme, height: 900);
        expect(find.text(ar.triadSetupTitle), findsWidgets);
        await _scrollThrough(tester);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('numbers use the numeric font, Arabic words the text font', (tester) async {
      await _pump(tester, const TriadScreen(), locale: 'ar');
      final context = tester.element(find.byType(TriadScreen));
      final numFont = context.type.num.fontFamily;
      expect(tester.widget<Text>(find.text('2,650.50')).style!.fontFamily, numFont);
      final word = tester.widget<Text>(find.text(ar.triadSignalPrice));
      expect(word.style!.fontFamily, isNot(numFont));
    });

    test('every TRIAD key exists in en and ar', () {
      final enKeys = AppLocalizations.keysFor('en').where((k) => k.startsWith('triad')).toSet();
      final arKeys = AppLocalizations.keysFor('ar').where((k) => k.startsWith('triad')).toSet();
      expect(enKeys, isNotEmpty);
      expect(arKeys, enKeys);
    });
  });
}
