// MOBILE-08: «مقترحات لك»: the section right after the AI setups in the Signals
// tab (top 3 + "See all"; empty / loading / error = one compact row), the full screen, both sources (strategy signal / AI setup),
// not_sized_yet (+ "Calculate size"), the empty state, the error states, and the
// "Strategies that fit now" block. EN + AR, light + dark, text scale 2.0. All on
// in-memory servers (never the real network).

import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/features/apex/view_models/apex_providers.dart';
import 'package:trading_app/features/coach/data/coach_repository.dart';
import 'package:trading_app/features/recommendations/views/recommendations_screen.dart';
import 'package:trading_app/features/recommendations/widgets/recommendation_card.dart';
import 'package:trading_app/features/strategy_lab/view_models/strategy_lab_providers.dart';
import 'package:trading_app/features/strategy_lab/views/strategy_lab_screen.dart';
import 'package:trading_app/features/strategy_lab/widgets/strategy_lab_card.dart';
import 'package:trading_app/features/strategy_signals/views/strategy_signals_screen.dart';
import 'package:trading_app/features/signals/views/signals_screen.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_recommendations.dart';
import '../../helpers/fake_strategy_lab.dart';
import '../../helpers/fake_strategy_signals.dart';
import '../../helpers/test_app.dart';

final _en = AppLocalizations(const Locale('en'));
final _ar = AppLocalizations(const Locale('ar'));

const _sizeOk = FakeReply(200, {
  'setup_id': 'setup-1',
  'lots': 0.25,
  'risk_amount': 100,
  'margin_required': 450.5,
  'feasible': true,
  'warnings': [],
  'inputs': {'balance': 10000, 'currency': 'USD', 'risk_per_trade_pct': 1.0},
});

Future<void> _pump(
  WidgetTester tester,
  String route,
  FakeRecommendationsServer server, {
  String locale = 'en',
  String theme = 'light',
  double height = 2400,
  FakeAiSetupsServer? ai,
  FakeStrategySignalsServer? live,
  bool settle = true,
  bool apex = false,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      ...aiSetupsOverrides(ai ?? FakeAiSetupsServer()),
      ...strategyLabOverrides(FakeStrategyLabRepository(), live: live),
      ...recommendationsOverrides(server),
      // the coach link is on, so the tab's last link row is there for the order check
      coachAvailableProvider.overrideWith((ref) async => true),
      // FINAL-APEX: كرت GOLD APEX (مخفي إلا لما الخادم يقول شغّال)
      if (apex) apexAvailableProvider.overrideWith((ref) async => true),
    ],
  ));
  if (settle) {
    await tester.pumpAndSettle();
  } else {
    await tester.pump();
  }
}

/// the app's real fonts (as `test/a11y/screens_a11y_test.dart`), so line breaks are real
Future<void> _loadAppFonts() async {
  const families = {
    'Inter': ['inter/Inter-Regular.ttf', 'inter/Inter-Medium.ttf', 'inter/Inter-SemiBold.ttf', 'inter/Inter-Bold.ttf'],
    'IBMPlexSansArabic': [
      'ibm_plex_sans_arabic/IBMPlexSansArabic-Regular.ttf',
      'ibm_plex_sans_arabic/IBMPlexSansArabic-Medium.ttf',
      'ibm_plex_sans_arabic/IBMPlexSansArabic-SemiBold.ttf',
    ],
    'NotoNaskhArabic': ['noto_naskh_arabic/NotoNaskhArabic.ttf'],
  };
  for (final entry in families.entries) {
    final loader = FontLoader(entry.key);
    for (final file in entry.value) {
      loader.addFont(rootBundle.load('assets/fonts/$file'));
    }
    await loader.load();
  }
}

/// [text] is drawn on a single line (normal text size, 375 px phone)
void _expectOneLine(WidgetTester tester, String text) {
  final paragraph = tester.renderObject<RenderParagraph>(find.text(text));
  final painter = TextPainter(text: paragraph.text, textDirection: paragraph.textDirection, textScaler: paragraph.textScaler)
    ..layout(maxWidth: paragraph.size.width);
  addTearDown(painter.dispose);
  expect(painter.computeLineMetrics().length, 1, reason: '"$text" wraps');
}

/// top edge of [finder] in the scrolled tab (scrolls it into view first)
Future<double> _top(WidgetTester tester, Finder finder) async {
  await scrollTo(tester, finder);
  final scrollable = tester.state<ScrollableState>(find.byType(Scrollable).first);
  return tester.getTopLeft(finder).dy + scrollable.position.pixels;
}

FakeRecommendationsServer _full() => FakeRecommendationsServer(
      items: [
        strategyRecoJson(),
        aiRecoJson(),
        strategyRecoJson(signalId: 'sig-2', strategyKey: 'macd_cross', direction: 'sell', score: 0.41, plan: null),
        aiRecoJson(setupId: 'setup-4', score: 0.3, size: {'lots': 0.12, 'risk_amount': 50, 'currency': 'USD', 'feasible': true}),
      ],
      fits: {
        '1h': [
          strategyFitJson(rank: 1, active: true, backtestReturn: 4.2),
          strategyFitJson(rank: 2, key: 'macd_cross', name: 'MACD', insufficient: true, decided: 4, won: 2),
        ],
        '4h': [strategyFitJson(rank: 1, key: 'macd_cross', name: 'MACD')],
      },
    );

FakeAiSetupsServer _aiWithPrices({FakeReply? size}) => FakeAiSetupsServer(
      details: {
        'ai:setup-1': predictionDetailJson(predictionJson(setupId: 'setup-1', direction: 'sell', outcome: 'open'), state: 'ARMED'),
      },
      sizeReply: size,
    );

void main() {
  setUpAll(_loadAppFonts);

  group('Signals tab section', () {
    testWidgets('the first 3 cards (compact) + "See all (4)" → the full screen with every card and the block',
        (tester) async {
      await _pump(tester, AppRoutes.signals, _full(), ai: _aiWithPrices());
      await scrollTo(tester, find.byKey(const ValueKey('reco-see-all')));
      expect(find.text(_en.recoTitle.toUpperCase()), findsOneWidget);
      expect(find.byType(RecommendationCard), findsNWidgets(3));
      // compact: what it is, direction, score, track line; no levels / reasons / size
      expect(find.text(_en.recoSourceStrategy), findsNWidgets(2));
      expect(find.byType(LinearProgressIndicator), findsNWidgets(3));
      expect(find.text('2412.35'), findsNothing);
      expect(find.text(_en.recoReasonsTitle), findsNothing);
      expect(find.text(_en.recoNotSized), findsNothing);
      await tester.tap(find.byKey(const ValueKey('reco-see-all')));
      await tester.pumpAndSettle();
      expect(find.byType(RecommendationsScreen), findsOneWidget);
      expect(find.text(_en.recoIntro), findsOneWidget);
      await scrollTo(tester, find.byType(NotAdviceNotice));
      expect(find.byType(RecommendationCard), findsWidgets);
      expect(find.text(_en.recoFitTitle.toUpperCase()), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('strategy card: what it is, direction, entry / stop / target, score bar, track line, reasons, size',
        (tester) async {
      await _pump(tester, AppRoutes.recommendations, FakeRecommendationsServer(items: [strategyRecoJson()]));
      final card = find.byType(RecommendationCard);
      Finder inCard(Finder f) => find.descendant(of: card, matching: f);
      expect(inCard(find.text(_en.recoSourceStrategy)), findsOneWidget);
      expect(inCard(find.text(_en.directionLong)), findsOneWidget);
      expect(inCard(find.text('2412.35')), findsOneWidget);
      expect(inCard(find.text('2398.10')), findsOneWidget);
      expect(inCard(find.text('2426.60')), findsOneWidget);
      expect(inCard(find.text('47')), findsOneWidget);
      expect(inCard(find.byType(LinearProgressIndicator)), findsOneWidget);
      expect(tester.widget<LinearProgressIndicator>(inCard(find.byType(LinearProgressIndicator))).value, closeTo(0.47, 1e-9));
      expect(inCard(find.textContaining('Won 70 of 120')), findsOneWidget);
      expect(inCard(find.text(_en.recoReasonsTitle)), findsOneWidget);
      expect(inCard(find.text(_en.recoReasonFresh)), findsNothing);
      expect(inCard(find.textContaining('Candles since it appeared')), findsOneWidget);
      expect(inCard(find.text(_en.ssLots)), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp('Score 47 out of 100')), findsOneWidget);
    });

    testWidgets('tap a strategy card → «My strategy signals» with that signal marked "From “For you”"', (tester) async {
      final live = FakeStrategySignalsServer(signals: [liveSignalJson(id: 'sig-1')]);
      await _pump(tester, AppRoutes.recommendations, FakeRecommendationsServer(items: [strategyRecoJson()]), live: live);
      await tester.tap(find.byType(RecommendationCard));
      await tester.pumpAndSettle();
      expect(find.byType(StrategySignalsScreen), findsOneWidget);
      expect(find.text(_en.recoFromForYou), findsOneWidget);
      expect(find.text(_en.ssFromNotification), findsNothing);
    });

    testWidgets('AI card, not sized yet: levels from the setup, "Calculate size" → GET /ai/setups/{id}/size → lots',
        (tester) async {
      final ai = _aiWithPrices(size: _sizeOk);
      await _pump(tester, AppRoutes.recommendations, FakeRecommendationsServer(items: [aiRecoJson()]), ai: ai);
      final card = find.byType(RecommendationCard);
      Finder inCard(Finder f) => find.descendant(of: card, matching: f);
      expect(inCard(find.text(_en.aiSetupBadge)), findsOneWidget);
      expect(inCard(find.text(_en.directionShort)), findsOneWidget);
      expect(inCard(find.text('2400.50')), findsOneWidget);
      expect(inCard(find.text('2396.00')), findsOneWidget);
      expect(inCard(find.text('2407.25')), findsOneWidget);
      expect(inCard(find.textContaining(_en.recoReasonPrior('6', '20').substring(0, 20))), findsOneWidget);
      expect(inCard(find.text(_en.recoNotSized)), findsOneWidget);
      expect(ai.sent('GET', '/size'), isEmpty, reason: 'nothing is sized until asked');

      await tester.tap(find.byKey(const ValueKey('reco-size-setup-1')));
      await tester.pumpAndSettle();
      expect(ai.sent('GET', '/ai/setups/setup-1/size'), isNotEmpty);
      expect(inCard(find.text('0.25')), findsOneWidget);
      expect(inCard(find.text(_en.recoNotSized)), findsNothing);
    });

    testWidgets('AI card, size needs risk limits (422) → the hint + "Set risk limits"', (tester) async {
      final ai = _aiWithPrices(size: const FakeReply(422, {'detail': 'Set a balance in your risk profile'}));
      await _pump(tester, AppRoutes.recommendations, FakeRecommendationsServer(items: [aiRecoJson()]), ai: ai);
      await tester.tap(find.byKey(const ValueKey('reco-size-setup-1')));
      await tester.pumpAndSettle();
      expect(find.text(_en.recoSizeNeedsLimits), findsOneWidget);
      expect(find.text(_en.recoSetLimits), findsOneWidget);
    });

    testWidgets('AI card with a stored size: lots shown, no "Calculate size"', (tester) async {
      await _pump(
        tester,
        AppRoutes.recommendations,
        FakeRecommendationsServer(items: [aiRecoJson(size: {'lots': 0.12, 'risk_amount': 50, 'currency': 'USD', 'feasible': true})]),
      );
      expect(find.text('0.12'), findsOneWidget);
      expect(find.text(_en.recoSizeNow), findsNothing);
    });

    testWidgets('order: gold card → GOLD APEX → current setup → AI performance → «مقترحات لك» → Strategy lab '
        '(one entry) → past setups → coach link → notice', (tester) async {
      await _pump(tester, AppRoutes.signals, _full(), ai: _aiWithPrices(), apex: true);
      final gold = await _top(tester, find.text(_en.aiFollowGold));
      // FINAL-APEX: GOLD APEX مباشرة تحت كرت الذهب (تحت «أعلمني بفرص الذهب الجديدة»)، قبل الـ setup الحالي
      final apexCard = find.byKey(const ValueKey('apex-hub-link'));
      final goldCard = find.byWidgetPredicate(
        (w) => w.key is ValueKey<String> && (w.key! as ValueKey<String>).value.startsWith('ai-header-'),
      );
      final apexTop = await _top(tester, apexCard);
      final goldBottom = tester.getBottomLeft(goldCard).dy +
          tester.state<ScrollableState>(find.byType(Scrollable).first).position.pixels;
      final current = await _top(
        tester,
        find.byWidgetPredicate(
          (w) => w.key is ValueKey<String> && (w.key! as ValueKey<String>).value.startsWith('ai-current-'),
        ),
      );
      expect(find.text('GOLD APEX v5.06'), findsOneWidget);
      expect(gold, lessThan(apexTop));
      expect(goldBottom, lessThanOrEqualTo(apexTop));
      expect(apexTop, lessThan(current));
      // the AI performance block, by its key: no stats in this fake, so it is there with zero height (not scrolled to)
      final perfBlock = find.byWidgetPredicate(
        (w) => w.key is ValueKey<String> && (w.key! as ValueKey<String>).value.startsWith('ai-performance-'),
        skipOffstage: false,
      );
      expect(perfBlock, findsOneWidget);
      final perf =
          tester.getTopLeft(perfBlock).dy + tester.state<ScrollableState>(find.byType(Scrollable).first).position.pixels;
      final reco = await _top(tester, find.byKey(const ValueKey('reco-section')));
      final lab = await _top(tester, find.byType(StrategyLabSection));
      final past = await _top(tester, find.text(_en.aiPastTitle.toUpperCase()));
      final coach = await _top(tester, find.byType(CoachLink));
      final notice = await _top(tester, find.byType(NotAdviceNotice));
      expect(gold, lessThan(perf));
      expect(perf, lessThan(reco));
      expect(reco, lessThan(lab));
      expect(lab, lessThan(past));
      expect(past, lessThan(coach));
      expect(coach, lessThan(notice));
      expect(find.byType(StrategyLabSection), findsOneWidget);
    });

    testWidgets('empty: one compact row (no big card, no section title, no extra links) → the full screen',
        (tester) async {
      await _pump(tester, AppRoutes.signals, FakeRecommendationsServer());
      final row = find.byKey(const ValueKey('reco-compact-empty'));
      await scrollTo(tester, row);
      expect(row, findsOneWidget);
      expect(find.text(_en.recoNoneTitle), findsOneWidget);
      expect(find.byKey(const ValueKey('reco-empty')), findsNothing);
      expect(find.text(_en.recoTitle.toUpperCase()), findsNothing);
      expect(find.byType(RecommendationCard), findsNothing);
      // no duplicate entries from this feature: the lab is reached from its own section only
      expect(find.descendant(of: row, matching: find.text(_en.labOpen)), findsNothing);
      expect(find.descendant(of: row, matching: find.text(_en.recoFitTitle)), findsNothing);
      expect(find.text(_en.recoFitTitle), findsNothing);
      expect(find.byType(SignalsScreen), findsOneWidget);
      expect(find.text(_en.labOpen).evaluate().length, lessThanOrEqualTo(1));
      expect(find.byKey(const ValueKey('reco-empty-lab')), findsNothing);

      await tester.tap(row);
      await tester.pumpAndSettle();
      expect(find.byType(RecommendationsScreen), findsOneWidget);
      expect(find.byKey(const ValueKey('reco-empty')), findsOneWidget);
    });

    testWidgets('loading: a compact skeleton exactly as tall as the empty row', (tester) async {
      await _pump(tester, AppRoutes.signals, FakeRecommendationsServer());
      await scrollTo(tester, find.byKey(const ValueKey('reco-compact-empty')));
      final emptyHeight = tester.getSize(find.byKey(const ValueKey('reco-compact-empty'))).height;

      final pending = Completer<FakeReply>();
      final server = FakeRecommendationsServer();
      final handle = server.adapter.handler;
      server.adapter.handler = (o) => o.uri.path.endsWith('/me/recommendations') ? pending.future : handle(o);
      await tester.pumpWidget(const SizedBox());
      await _pump(tester, AppRoutes.signals, server, settle: false);
      for (var i = 0; i < 5; i++) {
        await tester.pump(const Duration(milliseconds: 100));
      }
      final loading = find.byKey(const ValueKey('reco-compact-loading'));
      await scrollTo(tester, loading);
      expect(tester.getSize(loading).height, emptyHeight);
      pending.complete(const FakeReply(200, []));
      await tester.pumpAndSettle();
      expect(find.byKey(const ValueKey('reco-compact-empty')), findsOneWidget);
    });

    testWidgets('gold alerts OFF: the row and the full screen ask to turn them on', (tester) async {
      await _pump(tester, AppRoutes.signals, FakeRecommendationsServer());
      await scrollTo(tester, find.byKey(const ValueKey('reco-compact-empty')));
      expect(find.text(_en.recoNoneHintFollowOff), findsOneWidget);
      _expectOneLine(tester, _en.recoNoneHintFollowOff);
      expect(find.text(_en.recoNoneHintFollowOn), findsNothing);
      await tester.tap(find.byKey(const ValueKey('reco-compact-empty')));
      await tester.pumpAndSettle();
      expect(find.text(_en.recoEmptyFollowOff(_en.aiFollowGold, _en.navSignals)), findsOneWidget);
      expect(find.text(_en.recoEmptyFollowOn), findsNothing);
    });

    testWidgets('gold alerts ON: no "turn it on"; says none is ready and they will appear', (tester) async {
      await _pump(tester, AppRoutes.signals, FakeRecommendationsServer(), ai: FakeAiSetupsServer(follows: {kTestGoldId}));
      await scrollTo(tester, find.byKey(const ValueKey('reco-compact-empty')));
      expect(find.text(_en.recoNoneHintFollowOn), findsOneWidget);
      expect(find.text(_en.recoNoneHintFollowOff), findsNothing);
      await tester.tap(find.byKey(const ValueKey('reco-compact-empty')));
      await tester.pumpAndSettle();
      expect(find.text(_en.recoEmptyFollowOn), findsOneWidget);
      expect(find.textContaining(_en.aiFollowGold), findsNothing);
    });

    testWidgets('full screen: activating a strategy is mentioned (with the lab button) only when none is active',
        (tester) async {
      await _pump(tester, AppRoutes.recommendations, FakeRecommendationsServer());
      expect(find.text(_en.recoEmptyNoStrategy(_en.ssActivate)), findsOneWidget);
      expect(find.byKey(const ValueKey('reco-empty-lab')), findsOneWidget);
      await tester.tap(find.byKey(const ValueKey('reco-empty-lab')));
      await tester.pumpAndSettle();
      expect(find.byType(StrategyLabScreen), findsOneWidget);

      await tester.pumpWidget(const SizedBox());
      await _pump(
        tester,
        AppRoutes.recommendations,
        FakeRecommendationsServer(),
        live: FakeStrategySignalsServer(activations: [activationJson()]),
      );
      expect(find.byKey(const ValueKey('reco-empty')), findsOneWidget);
      expect(find.text(_en.recoEmptyNoStrategy(_en.ssActivate)), findsNothing);
      expect(find.byKey(const ValueKey('reco-empty-lab')), findsNothing);
    });

    testWidgets('Arabic: toggle ON / OFF wording', (tester) async {
      await _pump(tester, AppRoutes.signals, FakeRecommendationsServer(), locale: 'ar');
      await scrollTo(tester, find.byKey(const ValueKey('reco-compact-empty')));
      expect(find.text(_ar.recoNoneTitle), findsOneWidget);
      expect(find.text(_ar.recoNoneHintFollowOff), findsOneWidget);
      _expectOneLine(tester, _ar.recoNoneHintFollowOff);
      _expectOneLine(tester, _ar.recoNoneTitle);
      await tester.pumpWidget(const SizedBox());
      await _pump(tester, AppRoutes.signals, FakeRecommendationsServer(),
          locale: 'ar', ai: FakeAiSetupsServer(follows: {kTestGoldId}));
      await scrollTo(tester, find.byKey(const ValueKey('reco-compact-empty')));
      expect(find.text(_ar.recoNoneHintFollowOn), findsOneWidget);
      _expectOneLine(tester, _ar.recoNoneHintFollowOn);
    });
  });

  group('errors', () {
    Future<void> withReply(WidgetTester tester, FakeReply reply) async {
      final server = FakeRecommendationsServer()..fail = (o) => o.uri.path.endsWith('/me/recommendations') ? reply : null;
      await _pump(tester, AppRoutes.signals, server);
      await scrollTo(tester, find.byKey(const ValueKey('reco-compact-error')));
    }

    testWidgets('503: calm "off for now", no danger icon', (tester) async {
      await withReply(tester, const FakeReply(503, {'detail': 'Off'}));
      expect(find.text(_en.recoUnavailableTitle), findsOneWidget);
      expect(find.byIcon(Icons.error_outline_rounded), findsNothing);
    });

    testWidgets('403: our text, no retry', (tester) async {
      await withReply(tester, const FakeReply(403, {'detail': 'Forbidden'}));
      expect(find.text(_en.recoErrForbidden), findsOneWidget);
      expect(find.text(_en.recoRetry), findsNothing);
    });

    testWidgets('429: the wait from Retry-After', (tester) async {
      await withReply(tester, const FakeReply(429, {'detail': 'Slow down'}, {'Retry-After': '12'}));
      expect(find.text(_en.apiErrRateLimitedIn(12)), findsOneWidget);
    });

    testWidgets('500 → load error + Try again → loads', (tester) async {
      final server = FakeRecommendationsServer(items: [strategyRecoJson()])
        ..fail = (o) => const FakeReply(500, {'detail': 'Boom'});
      await _pump(tester, AppRoutes.signals, server);
      await scrollTo(tester, find.byKey(const ValueKey('reco-compact-error')));
      expect(find.text(_en.recoLoadError), findsOneWidget);
      server.fail = null;
      await tester.tap(find.byKey(const ValueKey('reco-retry')));
      await tester.pumpAndSettle();
      await scrollTo(tester, find.byType(RecommendationCard));
      expect(find.byType(RecommendationCard), findsOneWidget);
    });
  });

  group('Strategies that fit now', () {
    testWidgets('gold on the lab timeframe; rank, active, history, backtest; chip → new timeframe; tap → the lab',
        (tester) async {
      final server = _full();
      await _pump(tester, AppRoutes.recommendations, server);
      await scrollTo(tester, find.byKey(const ValueKey('reco-fit-macd_cross')));
      final q = server.sent('/recommendations/strategies').last.uri.queryParameters;
      expect((q['instrument_id'], q['timeframe']), (kTestGoldId, '1h'));
      expect(find.text('#1'), findsOneWidget);
      expect(find.text(_en.recoFitActive), findsOneWidget);
      expect(find.textContaining('${_en.recoFitInsufficient} ·'), findsOneWidget);
      expect(find.textContaining('+4.2%'), findsOneWidget);

      await tester.tap(find.byKey(const ValueKey('reco-fit-tf-4h')));
      await tester.pumpAndSettle();
      expect(server.sent('/recommendations/strategies').last.uri.queryParameters['timeframe'], '4h');
      expect(find.text(_en.recoFitActive), findsNothing);

      await scrollTo(tester, find.byKey(const ValueKey('reco-fit-macd_cross')));
      await tester.tap(find.byKey(const ValueKey('reco-fit-macd_cross')));
      await tester.pumpAndSettle();
      expect(find.byType(StrategyLabScreen), findsOneWidget);
      final container = ProviderScope.containerOf(tester.element(find.byType(StrategyLabScreen)));
      final settings = container.read(strategyLabSettingsProvider);
      expect((settings.strategyKey, settings.timeframe.apiValue), ('macd_cross', '4h'));
    });

    testWidgets('empty ranking and a failing ranking are shown in the block only', (tester) async {
      final server = FakeRecommendationsServer(items: [strategyRecoJson()]);
      await _pump(tester, AppRoutes.recommendations, server);
      await scrollTo(tester, find.text(_en.recoFitEmpty));
      expect(find.text(_en.recoFitEmpty), findsOneWidget);

      server.fail = (o) => o.uri.path.endsWith('/strategies') ? const FakeReply(500, {'detail': 'Boom'}) : null;
      await tester.tap(find.byKey(const ValueKey('reco-fit-tf-4h')));
      await tester.pumpAndSettle();
      expect(find.text(_en.recoFitLoadError), findsOneWidget);
      expect(find.byType(RecommendationCard), findsOneWidget);
    });
  });

  group('looks', () {
    for (final locale in ['en', 'ar']) {
      testWidgets('compact empty / error rows at text scale 2.0 ($locale): no overflow', (tester) async {
        useLargeText(tester);
        await _pump(tester, AppRoutes.signals, FakeRecommendationsServer(), locale: locale, height: 3200);
        await scrollTo(tester, find.byKey(const ValueKey('reco-compact-empty')));
        expect(tester.takeException(), isNull);
        await tester.pumpWidget(const SizedBox());
        final failing = FakeRecommendationsServer()..fail = (o) => const FakeReply(500, {'detail': 'Boom'});
        await _pump(tester, AppRoutes.signals, failing, locale: locale, theme: 'dark', height: 3200);
        await scrollTo(tester, find.byKey(const ValueKey('reco-retry')));
        expect(tester.takeException(), isNull);
      });
    }
    for (final theme in ['light', 'dark']) {
      for (final locale in ['en', 'ar']) {
        testWidgets('tab + full screen, text scale 2.0 ($theme, $locale): no overflow, Western digits', (tester) async {
          useLargeText(tester);
          final l10n = locale == 'en' ? _en : _ar;
          await _pump(tester, AppRoutes.signals, _full(), locale: locale, theme: theme, height: 3200, ai: _aiWithPrices());
          await scrollTo(tester, find.byKey(const ValueKey('reco-section')));
          expect(find.text(locale == 'en' ? l10n.recoTitle.toUpperCase() : l10n.recoTitle), findsOneWidget);
          expect(tester.takeException(), isNull);
          await scrollTo(tester, find.byKey(const ValueKey('reco-see-all')));
          await tester.tap(find.byKey(const ValueKey('reco-see-all')));
          await tester.pumpAndSettle();
          await scrollTo(tester, find.byType(NotAdviceNotice));
          expect(tester.takeException(), isNull);
          final texts = tester.widgetList<Text>(find.byType(Text)).map((t) => t.data ?? t.textSpan?.toPlainText() ?? '');
          for (final t in texts) {
            expect(RegExp('[٠-٩]').hasMatch(t), isFalse, reason: t);
          }
        });
      }
    }
  });
}
