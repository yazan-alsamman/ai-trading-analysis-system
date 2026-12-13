// G2 (قرار المستخدم 2026-12-13): الـ Home = شاشة الذهب. من فوق لتحت بس: كرت
// الذهب (السعر + 24س + حالة السوق)، سطر الـ AI setup (ARMED / ACTIVE بس)،
// الرسم مفتوح (نوع + أطر + مؤشرات + مستويات)، وزر "Set alert" العائم. ما في
// سهم رجوع، ولا أخبار ولا منشورات ولا قائمة أدوات. قاعدة البيانات القديمة،
// الحالات (تحميل / خطأ / فاضي / بلا اتصال)، العربي والثيمين والخط الكبير،
// تقليل الحركة، وسباق التحديث. (اختبارات شاشة الأداة المحذوفة انتقلت لهون.)

import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:syncfusion_flutter_charts/charts.dart';

import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/theme/app_dimens.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/feedback_states.dart';
import 'package:trading_app/core/widgets/not_advice_notice.dart';
import 'package:trading_app/core/widgets/price_flash.dart';
import 'package:trading_app/core/widgets/source_tag.dart';
import 'package:trading_app/features/alerts/view_models/alerts_view_model.dart';
import 'package:trading_app/features/alerts/widgets/set_alert_sheet.dart';
import 'package:trading_app/features/home/view_models/home_view_model.dart';
import 'package:trading_app/features/home/views/home_screen.dart';
import 'package:trading_app/features/home/widgets/ai_setup_line.dart';
import 'package:trading_app/features/home/widgets/gold_header_card.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';
import 'package:trading_app/features/markets/data/market_status.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/markets/view_models/market_view_model.dart';
import 'package:trading_app/features/markets/widgets/gold_chart.dart';
import 'package:trading_app/features/markets/widgets/last_updated_line.dart';
import 'package:trading_app/features/markets/widgets/market_status_pill.dart';
import 'package:trading_app/features/markets/widgets/price_chart.dart';
import 'package:trading_app/features/signals/views/ai_setup_detail_screen.dart';
import 'package:trading_app/features/signals/widgets/ai_setup_widgets.dart';
import 'package:trading_app/features/signals/widgets/ai_setups_section.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_market.dart';
import '../../helpers/test_app.dart';

Future<void> pumpHome(
  WidgetTester tester, {
  String locale = 'en',
  String theme = 'light',
  double height = 900,
  List<Override> overrides = const [],
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(home: HomeScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: overrides,
  ));
  await tester.pumpAndSettle();
}

/// الـ Home مع خادم AI setups وهمي (setup حالي أو لا)
Future<void> pumpHomeWithSetups(
  WidgetTester tester,
  FakeAiSetupsServer server, {
  String locale = 'en',
  String theme = 'light',
  double height = 900,
  bool viaRouter = false,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    viaRouter ? const TestApp() : const TestApp(home: HomeScreen()),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: aiSetupsOverrides(server),
  ));
  await tester.pumpAndSettle();
}

/// setup حالي بالحالة [state] والاتجاه [direction]
FakeAiSetupsServer _current({String state = 'ARMED', String direction = 'buy'}) => FakeAiSetupsServer(
      notifications: [
        aiNotificationJson(
          'n-live',
          aiSetupData(
            setupId: 'xauusd-intraday-$direction:1h:low:202610211400:2400.5',
            state: state,
            direction: direction,
            validUntil: kTestNow.add(const Duration(hours: 2)),
          ),
        ),
      ],
    );

ProviderContainer containerOf(WidgetTester tester) =>
    ProviderScope.containerOf(tester.element(find.byType(HomeScreen)));

/// المسافة بين أسفل كرت الذهب وأول أدوات الرسم
double _gapUnderHeader(WidgetTester tester) =>
    tester.getTopLeft(find.byType(ChartControls)).dy - tester.getBottomLeft(find.byType(GoldHeaderCard)).dy;

/// repository بأدوات بنتحكّم فيها (فاضي / خطأ / طلبات معلّقة)
final class FakeInstrumentsRepo extends FakeMarketDataRepository {
  FakeInstrumentsRepo() : super(source: FakeMarketSource(clock: () => kTestNow));

  Object? error;
  List<Instrument>? instrumentsOverride;
  final List<Completer<List<Instrument>>> pending = [];
  bool hold = false;

  @override
  Future<List<Instrument>> instruments() async {
    if (error != null) throw error!;
    if (hold) {
      final c = Completer<List<Instrument>>();
      pending.add(c);
      return c.future;
    }
    return instrumentsOverride ?? await super.instruments();
  }
}

void main() {
  // ── Layout ──────────────────────────────────────────────────

  group('layout: header, chart, Set alert only', () {
    for (final theme in ['light', 'dark']) {
      testWidgets('gold header, chart with its controls, Set alert; nothing else ($theme)', (tester) async {
        await pumpHome(tester, theme: theme);
        expect(find.text('Home'), findsOneWidget);
        expect(find.byType(GoldHeaderCard), findsOneWidget);
        expect(find.text('XAU/USD'), findsOneWidget);
        expect(find.text('Gold / US Dollar'), findsOneWidget);
        expect(find.byType(MarketStatusPill), findsOneWidget);
        expect(find.byType(PriceFlash), findsOneWidget);
        expect(find.textContaining('· 24h'), findsOneWidget);
        expect(find.byType(ChartControls), findsOneWidget);
        expect(find.byType(PriceChart), findsOneWidget);
        expect(find.byType(SfCartesianChart), findsOneWidget);
        expect(find.widgetWithText(FloatingActionButton, 'Set alert'), findsOneWidget);
        // G2: ما في قائمة، أخبار، منشورات، إجراءات سريعة، ولا سطر الجلسات
        expect(find.text('Watchlist'), findsNothing);
        expect(find.textContaining('London'), findsNothing);
        expect(find.byType(NotAdviceNotice), findsNothing);
        expect(find.byType(SourceTag), findsNothing);
        expect(find.text('Simulated'), findsNothing);
        expect(tester.takeException(), isNull);
      });
    }

    testWidgets('a top-level tab: no back arrow', (tester) async {
      await pumpHome(tester);
      expect(find.byType(BackButton), findsNothing);
      expect(find.byTooltip('Back'), findsNothing);
      expect(find.byIcon(Icons.arrow_back), findsNothing);
      expect(find.byIcon(Icons.notifications_none_rounded), findsOneWidget);
    });

    testWidgets('the chart takes the remaining height on a normal phone (above the Set alert button)', (tester) async {
      await pumpHome(tester, height: 812);
      final chart = tester.getRect(find.byType(PriceChart));
      expect(chart.height, greaterThan(HomeScreen.chartMinHeight));
      // ends just above the reserve for the floating button: no scroll needed
      expect(chart.bottom, closeTo(812 - HomeScreen.fabReserve, 1));
      final fab = tester.getRect(find.byType(FloatingActionButton));
      expect(fab.top, greaterThanOrEqualTo(chart.bottom - 1), reason: 'the button never covers the chart');
    });

    testWidgets('a short phone: the chart keeps its minimum height and the page scrolls', (tester) async {
      await pumpHome(tester, height: 560);
      expect(tester.getSize(find.byType(PriceChart)).height, HomeScreen.chartMinHeight);
      final scroll = tester.state<ScrollableState>(find.byType(Scrollable).first);
      expect(scroll.position.maxScrollExtent, greaterThan(0));
    });

    testWidgets('loading: skeletons for the header and the chart', (tester) async {
      final repo = FakeInstrumentsRepo()..hold = true;
      usePhoneSize(tester);
      await tester.pumpWidget(await testScope(
        const TestApp(home: HomeScreen()),
        overrides: [marketDataRepositoryProvider.overrideWithValue(repo)],
      ));
      await tester.pump();
      expect(find.byType(GoldHeaderSkeleton), findsOneWidget);
      expect(find.byType(Skeleton), findsWidgets);
      expect(find.byType(PriceChart), findsNothing);
      repo.pending.single.complete(await FakeMarketDataRepository(source: FakeMarketSource(clock: () => kTestNow))
          .instruments());
      await tester.pumpAndSettle();
      expect(find.byType(GoldHeaderCard), findsOneWidget);
    });
  });

  // ── Header ──────────────────────────────────────────────────

  group('gold header', () {
    testWidgets('one screen-reader node: name, price in US dollars, 24h change, market status', (tester) async {
      final semantics = tester.ensureSemantics();
      await pumpHome(tester);
      final quote = containerOf(tester).read(quoteProvider('XAU/USD'))!;
      final label = tester.getSemantics(find.byType(MarketStatusPill)).label;
      expect(label, startsWith('Gold, '));
      expect(label, matches(RegExp(r'^Gold, \d{1,3}(,\d{3})*\.\d{2} US dollars, (up|down) \d+\.\d{2} percent in 24 hours')));
      expect(label, contains(quote.changePercent >= 0 ? 'up ' : 'down '));
      // tests have no socket: an open market = Delayed (R7a3)
      expect(label, endsWith(', Delayed'));
      semantics.dispose();
    });

    testWidgets('market closed: pill + "Opens …" line, no flash; spoken "Market closed, opens <day> <time>"',
        (tester) async {
      final semantics = tester.ensureSemantics();
      final opens = DateTime.utc(2026, 10, 25, 22);
      await pumpHome(tester, overrides: [
        marketStatusProvider.overrideWith((ref, symbol) => MarketStatus.closed(opensAt: opens)),
      ]);
      expect(find.text('Market closed'), findsOneWidget);
      expect(find.textContaining('Opens '), findsOneWidget);
      expect(tester.widget<PriceFlash>(find.byType(PriceFlash)).flash, isFalse);
      final label = tester.getSemantics(find.byType(MarketStatusPill)).label;
      expect(label, contains('in 24 hours, Market closed, opens '));
      // G2 stale-data rule: closed + online = no Last updated, no Old data
      expect(find.byType(LastUpdatedLine), findsNothing);
      expect(find.text('Old data'), findsNothing);
      semantics.dispose();
    });

    testWidgets('Live: the pill says Live, the price flashes on a new tick', (tester) async {
      await pumpHome(tester, overrides: [
        marketStatusProvider.overrideWith((ref, symbol) => MarketStatus.live),
      ]);
      expect(find.text('Live'), findsOneWidget);
      expect(tester.widget<PriceFlash>(find.byType(PriceFlash)).flash, isTrue);
    });

    testWidgets('the 24h change shows an arrow and a word, never colour alone', (tester) async {
      await pumpHome(tester);
      expect(find.textContaining(RegExp(r'^(Up|Down|Unchanged) · 24h$')), findsOneWidget);
    });
  });

  // ── Stale-data rule (USER DECISION 2026-12-13) ──────────────

  group('stale-data rule', () {
    testWidgets('open market, old price (online): the Delayed pill alone, no badge, no Last updated',
        (tester) async {
      await pumpHome(tester, overrides: [
        marketStatusProvider.overrideWith((ref, symbol) => MarketStatus.delayed),
      ]);
      expect(find.text('Delayed'), findsOneWidget);
      expect(find.text('Old data'), findsNothing);
      expect(find.byType(LastUpdatedLine), findsNothing);
    });

    for (final (locale, last) in [('en', 'Last updated'), ('ar', 'آخر تحديث')]) {
      testWidgets('offline ($locale, any market state): "Last updated <time>", no Old data badge', (tester) async {
        await pumpHome(tester, locale: locale, overrides: [
          simulatedOfflineProvider.overrideWith((ref) => true),
          marketStatusProvider.overrideWith((ref, symbol) => const MarketStatus.closed()),
        ]);
        expect(find.descendant(of: find.byType(GoldHeaderCard), matching: find.textContaining(last)), findsOneWidget);
        expect(find.text('Old data'), findsNothing);
        expect(find.text('بيانات قديمة'), findsNothing);
        expect(tester.widget<LastUpdatedLine>(find.byType(LastUpdatedLine)).showOldTag, isFalse);
      });
    }

    testWidgets('offline, saved price days old: still no Old data badge (only the time)', (tester) async {
      await pumpHome(tester, overrides: [
        simulatedOfflineProvider.overrideWith((ref) => true),
        marketNowProvider.overrideWithValue(() => kTestNow.add(const Duration(days: 3))),
      ]);
      expect(find.textContaining('Last updated'), findsOneWidget);
      expect(find.text('Old data'), findsNothing);
    });

    group('Signals gold header follows the same rule', () {
      Future<void> pumpSignals(WidgetTester tester, List<Override> extra) async {
        usePhoneSize(tester, height: 2400);
        await tester.pumpWidget(await testScope(
          const TestApp(initialRoute: '/signals'),
          overrides: [...aiSetupsOverrides(FakeAiSetupsServer()), ...extra],
        ));
        await tester.pumpAndSettle();
      }

      Finder inHeader(Finder f) => find.descendant(of: find.byType(AiInstrumentHeaderCard), matching: f);

      testWidgets('closed + online: pill and Opens only', (tester) async {
        await pumpSignals(tester, [
          marketStatusProvider.overrideWith((ref, symbol) => MarketStatus.closed(opensAt: DateTime.utc(2026, 10, 25, 22))),
        ]);
        expect(inHeader(find.text('Market closed')), findsOneWidget);
        expect(inHeader(find.textContaining('Opens ')), findsOneWidget);
        expect(inHeader(find.textContaining('Last updated')), findsNothing);
        expect(find.text('Old data'), findsNothing);
      });

      testWidgets('open + stale (online): Delayed only', (tester) async {
        await pumpSignals(tester, [marketStatusProvider.overrideWith((ref, symbol) => MarketStatus.delayed)]);
        expect(inHeader(find.text('Delayed')), findsOneWidget);
        expect(inHeader(find.textContaining('Last updated')), findsNothing);
        expect(find.text('Old data'), findsNothing);
      });

      testWidgets('offline: Last updated shown, no Old data badge', (tester) async {
        await pumpSignals(tester, [simulatedOfflineProvider.overrideWith((ref) => true)]);
        expect(inHeader(find.textContaining('Last updated')), findsOneWidget);
        expect(find.text('Old data'), findsNothing);
      });
    });
  });

  // ── AI setup line ───────────────────────────────────────────

  group('AI setup line', () {
    for (final (state, direction, title) in [
      ('ARMED', 'buy', 'AI setup: Buy gold'),
      ('ACTIVE', 'sell', 'AI setup: Sell gold'),
    ]) {
      testWidgets('$state $direction: one violet row "$title", state badge, View', (tester) async {
        final semantics = tester.ensureSemantics();
        await pumpHomeWithSetups(tester, _current(state: state, direction: direction));
        expect(find.byType(AiSetupLine), findsOneWidget);
        expect(find.text(title), findsOneWidget);
        expect(find.text('View'), findsOneWidget);
        expect(find.descendant(of: find.byType(AiSetupLine), matching: find.byType(AiStateBadge)), findsOneWidget);
        // one node: title, state, View (+ hint), a button
        final node = tester.getSemantics(find.text(title));
        expect(node.label, startsWith('$title, '));
        expect(node.label, endsWith(', View'));
        expect(node.getSemanticsData().flagsCollection.isButton, isTrue);
        expect(tester.getSize(find.byType(AiSetupLine)).height, greaterThanOrEqualTo(48));
        semantics.dispose();
      });
    }

    for (final state in ['EXPIRED', 'CLOSED', 'CANCELLED']) {
      testWidgets('$state: nothing at all, no leftover space', (tester) async {
        await pumpHomeWithSetups(tester, _current(state: state));
        expect(find.textContaining('AI setup'), findsNothing);
        expect(find.text('View'), findsNothing);
        expect(_gapUnderHeader(tester), AppSpacing.lg, reason: 'the same gap as without the line');
      });
    }

    testWidgets('no setup at all: nothing, and the chart starts right under the header', (tester) async {
      await pumpHomeWithSetups(tester, FakeAiSetupsServer());
      expect(find.textContaining('AI setup'), findsNothing);
      expect(_gapUnderHeader(tester), AppSpacing.lg);
    });

    testWidgets('shown: the line sits between the header and the chart', (tester) async {
      await pumpHomeWithSetups(tester, _current());
      final line = tester.getRect(find.byType(AiSetupLine));
      expect(line.top, greaterThanOrEqualTo(tester.getBottomLeft(find.byType(GoldHeaderCard)).dy));
      expect(line.bottom, lessThanOrEqualTo(tester.getTopLeft(find.byType(ChartControls)).dy));
    });

    testWidgets('tap opens the AI setup detail (inside the Home tab, bar visible)', (tester) async {
      await pumpHomeWithSetups(tester, _current(), viaRouter: true);
      await tester.tap(find.text('AI setup: Buy gold'));
      await tester.pumpAndSettle();
      expect(find.byType(AiSetupDetailScreen), findsOneWidget);
      expect(find.byType(NavigationBar).hitTestable(), findsOneWidget);
    });

    testWidgets('not gated by the follow switch (the setup is readable without following)', (tester) async {
      await pumpHomeWithSetups(tester, _current()); // follows: none
      expect(find.text('AI setup: Buy gold'), findsOneWidget);
    });

    for (final (locale, theme) in [('ar', 'light'), ('ar', 'dark'), ('en', 'dark')]) {
      testWidgets('$locale $theme, text scale 2.0: the line wraps, no overflow', (tester) async {
        useLargeText(tester);
        await pumpHomeWithSetups(tester, _current(), locale: locale, theme: theme, height: 2400);
        expect(tester.takeException(), isNull);
        if (locale == 'ar') {
          expect(find.text('فرصة ذكاء اصطناعي: شراء الذهب'), findsOneWidget);
          expect(find.text('عرض'), findsOneWidget);
          expect(Directionality.of(tester.element(find.byType(AiSetupLine))), TextDirection.rtl);
        }
      });
    }
  });

  // ── Chart (moved from the Market screen) ────────────────────

  group('chart on Home', () {
    testWidgets('timeframes 1m / 15m / 1h / 4h / 1D and chart type switch the chart', (tester) async {
      await pumpHome(tester);
      for (final tf in ['1m', '15m', '1h', '4h', '1D']) {
        expect(find.widgetWithText(ChoiceChip, tf), findsOneWidget, reason: tf);
      }
      final container = containerOf(tester);
      await tester.tap(find.widgetWithText(ChoiceChip, '4h'));
      await tester.pumpAndSettle();
      expect(container.read(marketViewModelProvider('XAU/USD')).timeframe.label, '4h');
      expect(tester.widget<PriceChart>(find.byType(PriceChart)).timeframe.label, '4h');

      await tester.tap(find.byTooltip('Line'));
      await tester.pumpAndSettle();
      expect(tester.widget<PriceChart>(find.byType(PriceChart)).chartType, ChartType.line);
      await tester.tap(find.byTooltip('Area'));
      await tester.pumpAndSettle();
      expect(tester.widget<PriceChart>(find.byType(PriceChart)).chartType, ChartType.area);
      expect(tester.takeException(), isNull);
    });

    testWidgets('indicators sheet: RSI and MACD add panels under the chart, all in the same space',
        (tester) async {
      final semantics = tester.ensureSemantics();
      await pumpHome(tester, height: 1200);
      final before = tester.getSize(find.byType(PriceChart)).height;
      await tester.tap(find.text('Indicators'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('RSI 14'));
      await tester.tap(find.text('MACD (12, 26, 9)'));
      await tester.tap(find.text('SMA 20'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Done'));
      await tester.pumpAndSettle();
      expect(find.byType(SfCartesianChart), findsNWidgets(3)); // الرئيسي + لوحتين
      final on = containerOf(tester).read(marketViewModelProvider('XAU/USD')).indicators;
      expect(on, {ChartIndicator.rsi, ChartIndicator.macd, ChartIndicator.sma});
      expect(find.bySemanticsLabel('Indicators, 3 on'), findsOneWidget);
      // the main chart gives way to the panels: chart + panels keep the same height
      expect(tester.getSize(find.byType(PriceChart)).height, closeTo(before, 1));
      expect(tester.takeException(), isNull);
      semantics.dispose();
    });

    testWidgets('the chart has a screen-reader summary', (tester) async {
      final semantics = tester.ensureSemantics();
      await pumpHome(tester);
      final label = tester.getSemantics(find.byType(PriceChart)).label;
      expect(label, contains('XAU/USD'));
      expect(label, matches(RegExp(r'(Up|Down|Unchanged|Flat)')));
      semantics.dispose();
    });

    testWidgets('no full-screen mode', (tester) async {
      await pumpHome(tester);
      expect(find.byIcon(Icons.fullscreen), findsNothing);
      expect(find.byIcon(Icons.fullscreen_rounded), findsNothing);
      expect(find.byTooltip('Full screen'), findsNothing);
    });
  });

  // ── Set alert (moved from the Market screen) ────────────────

  group('Set alert', () {
    testWidgets('validation, then create → confirmed, listed in Notifications → Alerts', (tester) async {
      await pumpHome(tester);
      await tester.tap(find.text('Set alert'));
      await tester.pumpAndSettle();
      expect(find.byType(SetAlertSheet), findsOneWidget);
      expect(find.textContaining('Alert me when it rises to'), findsOneWidget);

      await tester.enterText(find.byType(TextField).first, '');
      await tester.tap(find.text('Create alert'));
      await tester.pumpAndSettle();
      expect(find.text('Enter a price'), findsOneWidget);

      await tester.tap(find.text('−1%'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Alert me when it falls to'), findsOneWidget);
      await tester.tap(find.text('Create alert'));
      await tester.pumpAndSettle();

      expect(find.byType(SetAlertSheet), findsNothing);
      expect(find.textContaining('Alert set: XAU/USD'), findsOneWidget);
      expect(containerOf(tester).read(alertsViewModelProvider).value, hasLength(1));
    });

    Future<void> createAndOpenAlerts(WidgetTester tester) async {
      await pumpHome(tester, height: 1400);
      await tester.tap(find.text('Set alert'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Create alert'));
      await tester.pumpAndSettle();
      ScaffoldMessenger.of(tester.element(find.byType(HomeScreen))).removeCurrentSnackBar();
      await tester.pumpAndSettle();
      await tester.tap(find.byIcon(Icons.notifications_none_rounded));
      await tester.pumpAndSettle();
      await tester.tap(find.textContaining(RegExp(r'^Alerts')).first);
      await tester.pumpAndSettle();
    }

    testWidgets('an alert from Home: swipe to delete in Notifications → Alerts, Undo brings it back', (tester) async {
      await createAndOpenAlerts(tester);
      expect(find.textContaining('Rises to'), findsOneWidget);
      await tester.drag(find.textContaining('Rises to'), const Offset(-600, 0));
      await tester.pumpAndSettle();
      expect(find.textContaining('Rises to'), findsNothing);
      expect(find.text('Alert deleted'), findsOneWidget);
      await tester.tap(find.text('Undo'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Rises to'), findsOneWidget);
    });

    testWidgets('an alert from Home: pause and resume in Notifications → Alerts', (tester) async {
      await createAndOpenAlerts(tester);
      await tester.tap(find.byTooltip('Pause'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Paused'), findsOneWidget);
      await tester.tap(find.byTooltip('Resume'));
      await tester.pumpAndSettle();
      expect(find.byTooltip('Pause'), findsOneWidget);
    });
  });

  // ── Locales, themes, text scale, motion ─────────────────────

  group('EN + AR, light + dark, text scale 2.0, reduced motion', () {
    testWidgets('Arabic: RTL, Arabic copy, no layout errors', (tester) async {
      await pumpHome(tester, locale: 'ar', theme: 'dark');
      expect(Directionality.of(tester.element(find.byType(HomeScreen))), TextDirection.rtl);
      expect(find.text('الرئيسية'), findsOneWidget);
      expect(find.text('قائمة المتابعة'), findsNothing);
      expect(tester.takeException(), isNull);
    });

    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('largest font ($locale, $theme): page scrolls, chart keeps its minimum, sheet fits',
            (tester) async {
          useLargeText(tester);
          await pumpHome(tester, locale: locale, theme: theme, height: 812);
          expect(tester.takeException(), isNull);
          for (final element in find.byType(RichText).evaluate()) {
            final p = element.renderObject;
            if (p is RenderParagraph && p.hasSize) {
              expect(p.didExceedMaxLines, isFalse, reason: '"${p.text.toPlainText()}" is cut off');
            }
          }
          await scrollTo(tester, find.byType(PriceChart));
          expect(tester.getSize(find.byType(PriceChart)).height, greaterThanOrEqualTo(HomeScreen.chartMinHeight));
          await tester.tap(find.byType(FloatingActionButton));
          await tester.pumpAndSettle();
          expect(find.byType(SetAlertSheet), findsOneWidget);
          expect(tester.takeException(), isNull);
        });
      }
    }

    testWidgets('reduced motion: a new price does not flash; no running animation', (tester) async {
      tester.platformDispatcher.accessibilityFeaturesTestValue = const FakeAccessibilityFeatures(disableAnimations: true);
      addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
      final repo = _TickingRepo();
      await pumpHome(tester, overrides: [
        marketDataRepositoryProvider.overrideWithValue(repo),
        marketStatusProvider.overrideWith((ref, symbol) => MarketStatus.live),
      ]);
      repo.tickController.add([Quote(symbol: 'XAU/USD', price: 2701.25, reference: 2600, time: kTestNow.add(const Duration(seconds: 3)))]);
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 16));
      expect(find.text('2701.25'), findsOneWidget);
      expect(tester.hasRunningAnimations, isFalse);
      expect(tester.widget<PriceChart>(find.byType(PriceChart)).animated, isTrue,
          reason: 'the chart turns its own animation off with reduced motion');
    });

    testWidgets('normal motion: a new price flashes', (tester) async {
      final repo = _TickingRepo();
      await pumpHome(tester, overrides: [
        marketDataRepositoryProvider.overrideWithValue(repo),
        marketStatusProvider.overrideWith((ref, symbol) => MarketStatus.live),
      ]);
      repo.tickController.add([Quote(symbol: 'XAU/USD', price: 2701.25, reference: 2600, time: kTestNow.add(const Duration(seconds: 3)))]);
      await tester.pump();
      await tester.pump(const Duration(milliseconds: 16));
      expect(tester.hasRunningAnimations, isTrue);
      await tester.pumpAndSettle();
    });
  });

  // ── States ──────────────────────────────────────────────────

  group('states', () {
    testWidgets('error state with Try again', (tester) async {
      final repo = FakeInstrumentsRepo()..error = StateError('down');
      await pumpHome(tester, overrides: [marketDataRepositoryProvider.overrideWithValue(repo)]);
      expect(find.byType(ErrorState), findsOneWidget);
      expect(find.text('Prices could not be loaded.'), findsOneWidget);
      expect(find.byType(FloatingActionButton), findsNothing);

      repo.error = null;
      await tester.tap(find.text('Try again'));
      await tester.pumpAndSettle();
      expect(find.byType(GoldHeaderCard), findsOneWidget);
    });

    testWidgets('gold not listed by the server → calm "not available" + Try again, no chart, no Set alert',
        (tester) async {
      final repo = FakeInstrumentsRepo()..instrumentsOverride = const [];
      await pumpHome(tester, overrides: [marketDataRepositoryProvider.overrideWithValue(repo)]);
      expect(find.text('Gold isn’t available right now'), findsOneWidget);
      expect(find.text('Try again'), findsOneWidget);
      expect(find.byType(PriceChart), findsNothing);
      expect(find.byType(FloatingActionButton), findsNothing);
    });

    testWidgets('pull to refresh: a failure keeps the price and shows a snackbar', (tester) async {
      final repo = FakeInstrumentsRepo();
      await pumpHome(tester, overrides: [marketDataRepositoryProvider.overrideWithValue(repo)]);
      repo.error = StateError('timeout');
      await tester.fling(find.byType(CustomScrollView), const Offset(0, 500), 1200);
      await tester.pumpAndSettle();
      expect(find.byType(GoldHeaderCard), findsOneWidget);
      expect(find.text('Prices could not be loaded.'), findsOneWidget);
    });

    test('refresh race: an older refresh never overwrites a newer one', () async {
      final repo = FakeInstrumentsRepo();
      final container = ProviderContainer(overrides: [
        connectivityOverride(),
        ...fakeMarketOverrides(),
        marketDataRepositoryProvider.overrideWithValue(repo),
      ]);
      addTearDown(container.dispose);
      container.listen(homeGoldViewModelProvider, (_, __) {});
      final gold = await container.read(homeGoldViewModelProvider.future);
      expect(gold?.symbol, 'XAU/USD');
      final all = await FakeMarketDataRepository(source: FakeMarketSource(clock: () => kTestNow)).instruments();

      repo.hold = true;
      final vm = container.read(homeGoldViewModelProvider.notifier);
      final older = vm.refresh();
      final newer = vm.refresh();
      repo.pending[1].complete(const []); // الأحدث بيخلص أول: الذهب مش معروض
      await newer;
      repo.pending[0].complete(all); // الأقدم بيخلص بعدين: لازم ينرمى
      await older;
      expect(container.read(homeGoldViewModelProvider).value, isNull);
    });

    testWidgets('a hidden Home (tab not shown) skips tick rebuilds and catches up when shown', (tester) async {
      final repo = _TickingRepo();
      final visible = ValueNotifier(false);
      addTearDown(visible.dispose);
      usePhoneSize(tester, height: 1100);
      await tester.pumpWidget(await testScope(
        TestApp(
          home: ValueListenableBuilder<bool>(
            valueListenable: visible,
            builder: (_, on, child) => TickerMode(enabled: on, child: child!),
            child: const HomeScreen(),
          ),
        ),
        overrides: [marketDataRepositoryProvider.overrideWithValue(repo)],
      ));
      await tester.pumpAndSettle();
      final gold = tester.widget<GoldHeaderCard>(find.byType(GoldHeaderCard)).instrument;
      final ticked = Quote(symbol: gold.symbol, price: 2711.5, reference: 2600, time: kTestNow.add(const Duration(seconds: 3)));

      repo.tickController.add([ticked]);
      await tester.pump();
      expect(find.text(gold.format(2711.5)), findsNothing, reason: 'hidden header did not rebuild');

      visible.value = true;
      await tester.pump();
      expect(find.text(gold.format(2711.5)), findsOneWidget, reason: 'shown again: latest price');
      await tester.pumpAndSettle();
    });
  });
}

/// السوق الوهمي بس النبضات يدوية
final class _TickingRepo extends FakeMarketDataRepository {
  _TickingRepo() : super(source: FakeMarketSource(clock: () => kTestNow));

  final tickController = StreamController<List<Quote>>.broadcast();

  @override
  Stream<List<Quote>> ticks() => tickController.stream;
}
