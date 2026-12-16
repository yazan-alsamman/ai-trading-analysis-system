// R7a2: the Signals tab shows ONLY real data (XAU/USD AI setups), with the new
// design (gold header card, current setup card + time left, AI performance
// tiles, past setup cards) and the AI setup detail in the same language.
// User decision 2026-12-12: simulated pairs, the Strategy card, "Request
// analysis" and the accuracy line are hidden from the tab (code kept); Home and
// the simulated Market screens are unchanged. Fake Dio only, never the network.

import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_animate/flutter_animate.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/clock.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/app_card.dart';
import 'package:trading_app/core/widgets/app_illustration.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/core/widgets/price_flash.dart';
import 'package:trading_app/core/widgets/stat_tiles.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';
import 'package:trading_app/features/markets/data/market_status.dart';
import 'package:trading_app/features/home/views/home_screen.dart';
import 'package:trading_app/features/markets/widgets/feed_status_pill.dart';
import 'package:trading_app/features/markets/widgets/market_status_pill.dart';
import 'package:trading_app/features/markets/widgets/price_chart.dart';
import 'package:trading_app/features/signals/views/ai_setup_detail_screen.dart';
import 'package:trading_app/features/signals/views/signals_screen.dart';
import 'package:trading_app/features/signals/widgets/ai_setup_widgets.dart';
import 'package:trading_app/features/signals/widgets/ai_setups_section.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/test_app.dart';

const _liveId = 'xauusd-intraday-buy:1h:low:202610211400:2400.5';
const _tpId = 'past-tp';
const _slId = 'past-sl';
const _expId = 'past-exp';
const _oddId = 'past-odd';

/// tp +0.41 R (Long), sl −1.02 R (Short), sl −1.01 R → average −0.54 R
List<Map<String, Object?>> _pastThree() => [
      predictionJson(setupId: _tpId, realizedR: 0.41, generatedAt: kTestNow.subtract(const Duration(days: 1))),
      predictionJson(
        setupId: _slId,
        direction: 'sell',
        outcome: 'sl_hit',
        realizedR: -1.02,
        generatedAt: kTestNow.subtract(const Duration(days: 2)),
      ),
      predictionJson(
        setupId: 'past-sl2',
        outcome: 'sl_hit',
        realizedR: -1.01,
        generatedAt: kTestNow.subtract(const Duration(days: 3)),
      ),
    ];

Map<String, Object?> _armed({Duration validFor = const Duration(hours: 2), bool late = false}) => aiNotificationJson(
      'n-live',
      aiSetupData(setupId: _liveId, validUntil: kTestNow.add(validFor), late: late),
    );

/// Section titles (Eyebrow) are upper case in English
Finder _eyebrow(String text) => find.text(text.toUpperCase());

Future<void> _pump(
  WidgetTester tester,
  String route, {
  FakeAiSetupsServer? server,
  String locale = 'en',
  String theme = 'light',
  List<Override> extra = const [],
  bool aiSetups = true,
  double height = 2400,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [...aiSetupsOverrides(server ?? FakeAiSetupsServer(), real: aiSetups ? const {'XAU/USD': kTestGoldId} : const <String, String>{}), ...extra],
  ));
  await tester.pumpAndSettle();
}

ProviderContainer _container(WidgetTester tester) =>
    ProviderScope.containerOf(tester.element(find.byType(SignalsScreen)));

void main() {
  // ── Real data only ──────────────────────────────────────────

  group('the Signals tab is real data only', () {
    void expectNoHiddenParts() {
      for (final pair in ['EUR/USD', 'GBP/USD', 'USD/JPY']) {
        expect(find.textContaining(pair), findsNothing, reason: pair);
      }
      expect(find.text('Strategy'), findsNothing);
      expect(find.text('Request analysis'), findsNothing);
      expect(find.textContaining('Model accuracy'), findsNothing);
      expect(find.text('AI insights'), findsNothing);
      expect(find.text('Simulated'), findsNothing);
    }

    testWidgets('real gold: no simulated pair, no Strategy card, no Request analysis, no accuracy line',
        (tester) async {
      await _pump(tester, AppRoutes.signals, server: FakeAiSetupsServer(predictions: _pastThree()));
      expect(find.byType(AiInstrumentHeaderCard), findsOneWidget);
      expectNoHiddenParts();
    });

    testWidgets('gold not listed by the server: a calm empty state, still none of the hidden parts', (tester) async {
      await _pump(tester, AppRoutes.signals, aiSetups: false);
      expect(find.text('AI setups are not available'), findsOneWidget);
      expect(find.byType(AppIllustration), findsOneWidget);
      expectNoHiddenParts();
    });

    testWidgets('G1: Home shows gold only, no simulated pair, no "Simulated" tag, no model read', (tester) async {
      await _pump(tester, AppRoutes.home);
      expect(find.text('XAU/USD'), findsWidgets);
      for (final pair in ['EUR/USD', 'GBP/USD', 'USD/JPY']) {
        expect(find.textContaining(pair), findsNothing, reason: pair);
      }
      expect(find.text('Simulated'), findsNothing);
      expect(find.textContaining('Model read'), findsNothing);
    });

    testWidgets('G2: an old pair link (EUR/USD) lands calmly on Home: no read, Request analysis, forecast or tag',
        (tester) async {
      await _pump(tester, '/home/market/EUR%2FUSD', height: 3000);
      expect(find.byType(HomeScreen), findsOneWidget);
      expect(testRouter(tester).state.uri.path, AppRoutes.home);
      expect(tester.takeException(), isNull);
      expect(find.text('Simulated'), findsNothing);
      expect(find.text('Request analysis'), findsNothing);
      expect(find.text('Forecast'), findsNothing);
    });
  });

  // ── Header card ─────────────────────────────────────────────

  group('gold header card', () {
    testWidgets('name, live price, 24h change with a word, market status pill, follow switch; the price opens Home',
        (tester) async {
      await _pump(tester, AppRoutes.signals);
      final header = find.byType(AiInstrumentHeaderCard);
      final quote = _container(tester).read(quoteProvider('XAU/USD'))!;
      final instrument = _container(tester).read(instrumentProvider('XAU/USD'))!;
      final price = instrument.format(quote.price);

      expect(find.descendant(of: header, matching: find.text('XAU/USD')), findsOneWidget);
      expect(find.descendant(of: header, matching: find.text('AI setups · 15m')), findsOneWidget);
      expect(find.descendant(of: header, matching: find.byType(PriceFlash)), findsOneWidget);
      expect(find.descendant(of: header, matching: find.text(price)), findsOneWidget);
      // R7a3: the market status pill (session + socket + price age), not the feed pill
      expect(find.descendant(of: header, matching: find.byType(MarketStatusPill)), findsOneWidget);
      expect(find.descendant(of: header, matching: find.byType(FeedStatusPill)), findsNothing);
      expect(find.descendant(of: header, matching: find.textContaining('· 24h')), findsOneWidget);
      expect(find.descendant(of: header, matching: find.byType(SwitchListTile)), findsOneWidget);
      expect(find.text('Notify me of new gold setups'), findsOneWidget);
      expect(find.text('Follow to get new setups when the AI finds one.'), findsOneWidget);
      // the price area is one button node that names the price and the 24h change
      expect(find.bySemanticsLabel(RegExp('^XAU/USD, ${RegExp.escape(price)}, (Up|Down|Unchanged) .*24h\$')),
          findsOneWidget);

      // G2: the gold chart is on Home → the price switches to the Home tab
      await tester.tap(find.text(price));
      await tester.pumpAndSettle();
      expect(find.byType(HomeScreen), findsOneWidget);
      expect(testRouter(tester).state.uri.path, AppRoutes.home);
      expect(find.text('Route not found'), findsNothing);
    });

    testWidgets('market closed: the pill says so', (tester) async {
      await _pump(
        tester,
        AppRoutes.signals,
        extra: [marketStatusProvider.overrideWith((ref, symbol) => const MarketStatus.closed())],
      );
      expect(
        find.descendant(of: find.byType(AiInstrumentHeaderCard), matching: find.text('Market closed')),
        findsOneWidget,
      );
    });
  });

  // ── Current setup ───────────────────────────────────────────

  group('current setup', () {
    testWidgets('large card: badges, three-column plan, R:R, time left (updates each minute), Late, View setup',
        (tester) async {
      final clock = StreamController<DateTime>();
      addTearDown(clock.close);
      await _pump(
        tester,
        AppRoutes.signals,
        server: FakeAiSetupsServer(
          follows: {kTestGoldId},
          notifications: [_armed(validFor: const Duration(hours: 2, minutes: 15), late: true)],
        ),
        extra: [clockProvider.overrideWith((ref) => clock.stream)],
      );
      clock.add(kTestNow);
      await tester.pumpAndSettle();
      final card = find.byType(AiSetupCard);
      expect(card, findsOneWidget);
      expect(_eyebrow('Current setup'), findsOneWidget);
      expect(find.descendant(of: card, matching: find.text('Long')), findsOneWidget);
      expect(find.descendant(of: card, matching: find.text('Armed')), findsOneWidget);
      final plan = find.descendant(of: card, matching: find.byType(AiPlanRow));
      for (final (label, value) in [('Entry', '2400.50'), ('Stop', '2396.00'), ('Target', '2407.25')]) {
        expect(find.descendant(of: plan, matching: find.text(label)), findsOneWidget);
        expect(find.descendant(of: plan, matching: find.text(value)), findsOneWidget);
      }
      // the three columns sit on one row
      expect(tester.getTopLeft(find.text('2400.50')).dy, tester.getTopLeft(find.text('2407.25')).dy);
      expect(find.text('1 : 1.5'), findsOneWidget);
      expect(find.text('Valid for 2 h 15 min'), findsOneWidget);
      expect(find.text('Late notice: the price may have moved since.'), findsOneWidget);
      expect(find.descendant(of: card, matching: find.text('View setup')), findsOneWidget);
      expect(
        find.bySemanticsLabel(RegExp(r'^Long, Armed, Entry 2400\.50, Stop 2396\.00, Target 2407\.25, .*Valid for 2 h 15 min')),
        findsOneWidget,
      );

      clock.add(kTestNow.add(const Duration(minutes: 1)));
      await tester.pumpAndSettle();
      expect(find.text('Valid for 2 h 14 min'), findsOneWidget);

      await tester.tap(find.text('View setup'));
      await tester.pumpAndSettle();
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
    });

    testWidgets('empty while following: the rare-setups text on the illustration disc', (tester) async {
      await _pump(tester, AppRoutes.signals, server: FakeAiSetupsServer(follows: {kTestGoldId}));
      expect(find.byType(AiSetupCard), findsNothing);
      expect(find.byType(AppIllustration), findsOneWidget);
      expect(find.textContaining('The AI checks gold every 15 minutes'), findsOneWidget);
      expect(find.textContaining('reach only people who follow'), findsNothing);
    });

    testWidgets('empty while not following: a different text', (tester) async {
      await _pump(tester, AppRoutes.signals);
      expect(find.byType(AppIllustration), findsOneWidget);
      expect(find.text('No current setup. New setups reach only people who follow gold.'), findsOneWidget);
      expect(find.textContaining('The AI checks gold'), findsNothing);
    });
  });

  // ── AI performance ──────────────────────────────────────────

  group('AI performance', () {
    testWidgets('4 equal-height tiles from the loaded history, signed average R, captions', (tester) async {
      await _pump(tester, AppRoutes.signals, server: FakeAiSetupsServer(predictions: _pastThree()));
      expect(_eyebrow('AI performance'), findsOneWidget);
      final tiles = find.descendant(of: find.byType(StatTiles), matching: find.byType(AppCard));
      expect(tiles, findsNWidgets(4));
      Finder value(String text) => find.descendant(of: find.byType(StatTiles), matching: find.text(text));
      expect(value('3'), findsOneWidget);
      expect(value('1'), findsOneWidget);
      expect(value('2'), findsOneWidget);
      expect(value('−0.54 R'), findsOneWidget);
      for (final label in ['Setups', 'Hit target', 'Hit stop', 'Average R']) {
        expect(value(label), findsOneWidget, reason: label);
      }
      // 2 per row, every tile of a row the same height
      final sizes = [for (var i = 0; i < 4; i++) tester.getSize(tiles.at(i))];
      expect(sizes[0].height, sizes[1].height);
      expect(sizes[2].height, sizes[3].height);
      expect(tester.getTopLeft(tiles.at(0)).dy, tester.getTopLeft(tiles.at(1)).dy);
      // each tile one node
      expect(find.bySemanticsLabel('3 setups'), findsOneWidget);
      expect(find.bySemanticsLabel('Average R, minus 0.54 R'), findsOneWidget);
      expect(find.text('Past results only, not a promise of future results.'), findsOneWidget);
      expect(find.text('Small sample'), findsOneWidget);
    });

    testWidgets('10 or more setups: no "Small sample"', (tester) async {
      final ten = [for (var i = 0; i < 10; i++) predictionJson(setupId: 'p$i', realizedR: 0.5)];
      await _pump(tester, AppRoutes.signals, server: FakeAiSetupsServer(predictions: ten), height: 4000);
      expect(find.bySemanticsLabel('10 setups'), findsOneWidget);
      expect(find.text('Small sample'), findsNothing);
    });

    testWidgets('no history: the section is hidden', (tester) async {
      await _pump(tester, AppRoutes.signals);
      expect(find.byType(StatTiles), findsNothing);
      expect(_eyebrow('AI performance'), findsNothing);
      expect(find.text('No past setups yet.'), findsOneWidget);
    });
  });

  // ── Past setups ─────────────────────────────────────────────

  group('past setups', () {
    testWidgets('cards: outcome icon + word, signed R large, R:R small; one node each; tap opens', (tester) async {
      await _pump(
        tester,
        AppRoutes.signals,
        height: 3200,
        server: FakeAiSetupsServer(predictions: [
          ..._pastThree().take(2),
          predictionJson(setupId: _expId, outcome: 'expired', realizedR: 0, generatedAt: kTestNow.subtract(const Duration(days: 4))),
          predictionJson(setupId: _oddId, outcome: 'half_closed', realizedR: null, generatedAt: kTestNow.subtract(const Duration(days: 5))),
        ]),
      );
      final cards = find.byType(AiPastSetupCard);
      expect(cards, findsNWidgets(4));
      for (final (i, icon, word) in [
        (0, Icons.check_rounded, 'Target hit'),
        (1, Icons.close_rounded, 'Stop hit'),
        (2, Icons.schedule_rounded, 'Expired'),
        (3, Icons.info_outline_rounded, 'half closed'),
      ]) {
        final card = cards.at(i);
        expect(find.descendant(of: card, matching: find.byIcon(icon)), findsOneWidget, reason: word);
        expect(find.descendant(of: card, matching: find.text(word)), findsOneWidget, reason: word);
      }
      expect(find.descendant(of: cards.at(0), matching: find.text('+0.41 R')), findsOneWidget);
      expect(find.descendant(of: cards.at(1), matching: find.text('−1.02 R')), findsOneWidget);
      expect(find.descendant(of: cards.at(2), matching: find.text('0.00 R')), findsOneWidget);
      expect(find.descendant(of: cards.at(0), matching: find.text('1 : 1.5')), findsOneWidget);
      // the R text is the large number style
      final r = tester.widget<Text>(find.descendant(of: cards.at(0), matching: find.text('+0.41 R')));
      expect(r.style!.fontSize, greaterThanOrEqualTo(20));
      // date + time in the device zone, then direction, outcome, signed R read as words
      expect(find.bySemanticsLabel(RegExp(r'^Past setup, \w{3} \d{1,2} \d{2}:\d{2}, Long, Target hit, plus 0\.41 R')),
          findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'^Past setup, .+, Short, Stop hit, minus 1\.02 R')), findsOneWidget);
      expect(tester.getSize(cards.at(0)).height, greaterThanOrEqualTo(48));

      await tester.tap(cards.at(1));
      await tester.pumpAndSettle();
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
    });
  });

  // ── Detail ──────────────────────────────────────────────────

  group('AI setup detail', () {
    double top(WidgetTester tester, Finder f) => tester.getTopLeft(f).dy;

    testWidgets('live: header + three-column plan + time left, then the chart, Size; NotAdviceNotice last',
        (tester) async {
      await _pump(
        tester,
        AppRoutes.aiSetup(_liveId),
        server: FakeAiSetupsServer(notifications: [_armed()]),
        height: 3200,
      );
      expect(find.text('Long'), findsOneWidget);
      expect(find.text('Armed'), findsOneWidget);
      expect(find.byType(AiPlanRow), findsOneWidget);
      expect(find.text('Valid for 2 h'), findsOneWidget);
      final chart = tester.widget<PriceChart>(find.byType(PriceChart));
      expect(chart.levels, const ChartLevels(entry: 2400.5, stop: 2396.0, target: 2407.25));
      expect(top(tester, find.byType(AiPlanRow)), lessThan(top(tester, find.byType(PriceChart))));
      expect(top(tester, find.byType(PriceChart)), lessThan(top(tester, _eyebrow('Size this trade'))));
      expect(top(tester, _eyebrow('Size this trade')), lessThan(top(tester, find.byType(NotAdviceNotice))));
      expect(_eyebrow('Outcome'), findsNothing);
      expect(_eyebrow('Confidence'), findsNothing);
    });

    testWidgets('past: plan, then the outcome card (icon + word, signed R, opened / closed); NotAdviceNotice last',
        (tester) async {
      final item = predictionJson(
        setupId: _tpId,
        realizedR: 0.41,
        generatedAt: kTestNow.subtract(const Duration(days: 1)),
        resolvedAt: kTestNow.subtract(const Duration(hours: 20)),
      );
      await _pump(
        tester,
        AppRoutes.aiSetup(_tpId),
        server: FakeAiSetupsServer(predictions: [item], details: {'ai:$_tpId': predictionDetailJson(item)}),
        height: 3200,
      );
      expect(find.byType(PriceChart), findsNothing);
      expect(find.byType(AiPlanRow), findsOneWidget);
      expect(_eyebrow('Outcome'), findsOneWidget);
      expect(find.byIcon(Icons.check_rounded), findsOneWidget);
      expect(find.text('Target hit'), findsOneWidget);
      expect(find.text('+0.41 R'), findsOneWidget);
      expect(find.textContaining(RegExp(r'^Opened .+')), findsOneWidget);
      expect(find.textContaining(RegExp(r'^Closed .+')), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'^Target hit, Result plus 0\.41 R, Opened .+, Closed .+')), findsOneWidget);
      expect(top(tester, find.byType(AiPlanRow)), lessThan(top(tester, _eyebrow('Outcome'))));
      expect(top(tester, _eyebrow('Outcome')), lessThan(top(tester, find.byType(NotAdviceNotice))));
      expect(_eyebrow('Size this trade'), findsNothing);
    });
  });

  // ── Reduced motion ──────────────────────────────────────────

  group('reduced motion', () {
    void reduceMotion(WidgetTester tester) {
      tester.platformDispatcher.accessibilityFeaturesTestValue = const FakeAccessibilityFeatures(disableAnimations: true);
      addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
    }

    Finder staggered() => find.ancestor(of: find.byType(AiPastSetupCard), matching: find.byType(Animate));

    testWidgets('past cards: no stagger with reduced motion', (tester) async {
      reduceMotion(tester);
      await _pump(tester, AppRoutes.signals, server: FakeAiSetupsServer(predictions: _pastThree()));
      expect(find.byType(AiPastSetupCard), findsNWidgets(3));
      expect(staggered(), findsNothing);
    });

    testWidgets('past cards: a short stagger without it', (tester) async {
      await _pump(tester, AppRoutes.signals, server: FakeAiSetupsServer(predictions: _pastThree()));
      expect(staggered(), findsWidgets);
    });

    for (final reduced in [true, false]) {
      testWidgets('price flash ${reduced ? 'off' : 'on'} (reduced motion $reduced)', (tester) async {
        if (reduced) reduceMotion(tester);
        final price = ValueNotifier<double>(2400);
        await tester.pumpWidget(await testScope(TestApp(
          home: Scaffold(
            body: ValueListenableBuilder<double>(
              valueListenable: price,
              builder: (context, p, _) => PriceFlash(price: p, text: p.toStringAsFixed(2)),
            ),
          ),
        )));
        await tester.pumpAndSettle();
        price.value = 2401;
        await tester.pump(const Duration(milliseconds: 30));
        final box = tester.widget<DecoratedBox>(
          find.descendant(of: find.byType(PriceFlash), matching: find.byType(DecoratedBox)).first,
        );
        final alpha = (box.decoration as BoxDecoration).color!.a;
        reduced ? expect(alpha, 0) : expect(alpha, greaterThan(0));
        await tester.pumpAndSettle();
      });
    }
  });

  // ── Locales, themes, largest text ───────────────────────────

  group('EN + AR, light + dark, text scale 2.0', () {
    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('Signals tab ($locale, $theme, 2.0)', (tester) async {
          useLargeText(tester);
          await _pump(
            tester,
            AppRoutes.signals,
            server: FakeAiSetupsServer(predictions: _pastThree(), notifications: [_armed(late: true)]),
            locale: locale,
            theme: theme,
            height: 7000,
          );
          expect(tester.takeException(), isNull);
          expect(find.byType(AiInstrumentHeaderCard), findsOneWidget);
          // the plan columns wrap into lines at large text
          expect(find.descendant(of: find.byType(AiSetupCard), matching: find.byType(AiLevelLine)), findsNWidgets(3));
          // one tile per row at large text
          final tiles = find.descendant(of: find.byType(StatTiles), matching: find.byType(AppCard));
          expect(tester.getTopLeft(tiles.at(0)).dy, lessThan(tester.getTopLeft(tiles.at(1)).dy));
          expect(find.byType(AiPastSetupCard), findsNWidgets(3));
          if (locale == 'ar') {
            expect(Directionality.of(tester.element(find.byType(AiInstrumentHeaderCard))), TextDirection.rtl);
            expect(find.text('أداء الذكاء الاصطناعي'), findsOneWidget);
            expect(find.text('عرض الفرصة'), findsOneWidget);
          }
        });

        testWidgets('past setup detail ($locale, $theme, 2.0)', (tester) async {
          useLargeText(tester);
          final item = predictionJson(
            setupId: _tpId,
            generatedAt: kTestNow.subtract(const Duration(days: 1)),
            resolvedAt: kTestNow.subtract(const Duration(hours: 20)),
          );
          await _pump(
            tester,
            AppRoutes.aiSetup(_tpId),
            server: FakeAiSetupsServer(predictions: [item], details: {'ai:$_tpId': predictionDetailJson(item)}),
            locale: locale,
            theme: theme,
            height: 6000,
          );
          expect(tester.takeException(), isNull);
          expect(find.byType(AiSetupDetailScreen), findsOneWidget);
          expect(find.byType(AiOutcomeBadge), findsOneWidget);
        });
      }
    }
  });

  testWidgets('the section is a sliver inside the tab (lazy past cards)', (tester) async {
    await _pump(tester, AppRoutes.signals, server: FakeAiSetupsServer(predictions: _pastThree()));
    expect(find.byType(AiSetupsSection), findsOneWidget);
    expect(find.byType(SliverList), findsWidgets);
  });
}
