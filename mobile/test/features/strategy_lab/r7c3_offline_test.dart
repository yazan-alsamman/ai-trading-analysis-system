// R7c3: مختبر الاستراتيجيات مع الاتصال: انقطاع = الإشارة الحالية مخفية فورًا وكرت
// Signals فيه بس "Open strategy lab" وولا طلب؛ رجوع الاتصال / التطبيق = طلب واحد
// بعد مهلة التهدئة والكرت بيرجع؛ تقلّب سريع = طلب واحد؛ الكتالوج والاختبارات
// السابقة والسؤال عن الاختبار الشغّال على نفس القاعدة. ولا خادم حقيقي.

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/app_lifecycle.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/app_button.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/strategy_lab/data/strategy_lab_repository.dart';
import 'package:trading_app/features/strategy_lab/models/strategy_lab_models.dart';
import 'package:trading_app/features/strategy_lab/view_models/strategy_lab_providers.dart';
import 'package:trading_app/features/strategy_lab/views/strategy_lab_screen.dart';
import 'package:trading_app/features/strategy_lab/widgets/strategy_lab_card.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_strategy_lab.dart';
import '../../helpers/test_app.dart';

final _lastBar = DateTime.utc(2026, 10, 21, 13); // kTestNow 14:05 → آخر شمعة 1h مغلقة

Finder _eyebrow(String text) => find.text(text.toUpperCase());

const _offlineLine = 'You’re offline. Backtests need a connection.';
const _pastOfflineLine = 'You’re offline. Past backtests will load when you’re back online.';

FakeStrategyLabRepository _repoWithBuy() => FakeStrategyLabRepository(
      previewReply: previewJson(lastBar: _lastBar, signals: [(_lastBar, 'buy', 'ema_cross_up')]),
    )..list.add(backtestJson(headline: const {'total_return_pct': 12.3, 'win_rate_pct': 38.3, 'trades': 47}));

Future<FakeStrategyLabRepository> _pump(
  WidgetTester tester,
  String route,
  FakeConnectivitySource net, {
  FakeStrategyLabRepository? repo,
  String locale = 'en',
}) async {
  final r = repo ?? _repoWithBuy();
  usePhoneSize(tester, height: 3000);
  await tester.pumpWidget(await testScope(
    TestApp(initialRoute: route),
    locale: locale,
    prefs: {themeModeStorageKey: 'light'},
    overrides: [
      ...aiSetupsOverrides(FakeAiSetupsServer(), real: const {'XAU/USD': kTestGoldId}),
      ...strategyLabOverrides(r),
      connectivityOverride(net),
      appActiveProvider.overrideWith(_Active.new),
    ],
  ));
  await tester.pumpAndSettle();
  return r;
}

/// التطبيق بالواجهة / بالخلفية (متل AppLifecycleListener: resumed / paused)
final class _Active extends AppActiveNotifier {
  @override
  bool build() => true;

  void set(bool value) => state = value;
}

Future<void> _go(WidgetTester tester, FakeConnectivitySource net, NetworkStatus status) async {
  net.emit(status);
  await tester.pump();
  await tester.pump();
}

/// التطبيق للخلفية ورجوع
Future<void> _backgroundAndResume(WidgetTester tester) async {
  final active = ProviderScope.containerOf(tester.element(find.byType(Scaffold).first)).read(appActiveProvider.notifier) as _Active;
  active.set(false);
  await tester.pump();
  active.set(true);
  await tester.pump();
}

int _count(FakeStrategyLabRepository repo, String call) => repo.calls.where((c) => c == call).length;

Finder _inCard(Finder f) => find.descendant(of: find.byType(StrategyLabSection), matching: f);

void main() {
  group('current signal offline / reconnect (R7c3)', () {
    testWidgets('lab: offline hides the current-signal section at once, no request; Run disabled + offline line', (tester) async {
      final net = FakeConnectivitySource();
      final repo = await _pump(tester, AppRoutes.strategyLab, net);
      expect(_eyebrow('Current signal'), findsOneWidget);
      expect(find.text('Buy'), findsOneWidget);
      final previews = repo.previews.length;
      final lists = _count(repo, 'list');

      await _go(tester, net, NetworkStatus.offline);
      expect(_eyebrow('Current signal'), findsNothing);
      expect(find.text('Buy'), findsNothing, reason: 'never a stale signal');
      expect(find.text(_offlineLine), findsOneWidget);
      expect(tester.widget<AppButton>(find.widgetWithText(AppButton, 'Run backtest')).onPressed, isNull);

      // ولا طلب وهو offline: ولا بالوقت، ولا بتغيير الإطار، ولا بالسحب للتحديث
      await tester.pump(const Duration(minutes: 6));
      await tester.tap(find.widgetWithText(ChoiceChip, '4h'));
      await tester.pumpAndSettle();
      await tester.fling(find.byType(CustomScrollView), const Offset(0, 400), 1000);
      await tester.pumpAndSettle();
      expect(repo.previews.length, previews);
      expect(_count(repo, 'list'), lists);
      expect(_eyebrow('Current signal'), findsNothing);
    });

    testWidgets('Signals tab card: offline = only "Open strategy lab" at once; back online = one request, card returns', (tester) async {
      final net = FakeConnectivitySource();
      final repo = await _pump(tester, AppRoutes.signals, net);
      expect(_inCard(find.text('Buy')), findsOneWidget);
      expect(_inCard(find.text('Last backtest')), findsOneWidget);
      final previews = repo.previews.length;
      final lists = _count(repo, 'list');

      await _go(tester, net, NetworkStatus.offline);
      expect(_inCard(find.text('Open strategy lab')), findsOneWidget);
      expect(_inCard(find.text('Buy')), findsNothing);
      expect(_inCard(find.text('Rule-based · not AI')), findsNothing);
      expect(_inCard(find.text('Last backtest')), findsNothing);
      expect(repo.previews.length, previews);

      await _go(tester, net, NetworkStatus.online);
      await tester.pump(kLabRefreshDebounce - const Duration(milliseconds: 100));
      expect(repo.previews.length, previews, reason: 'waits for the debounce');
      expect(_inCard(find.text('Buy')), findsNothing, reason: 'nothing old shown before the answer');
      await tester.pump(const Duration(milliseconds: 100));
      await tester.pumpAndSettle();
      expect(repo.previews.length, previews + 1, reason: 'one request per reconnect');
      expect(_count(repo, 'list'), lists + 1);
      expect(_inCard(find.text('Buy')), findsOneWidget);
      expect(_inCard(find.text('Last backtest')), findsOneWidget);

      await tester.pump(const Duration(seconds: 30));
      expect(repo.previews.length, previews + 1, reason: 'no loop');
    });

    testWidgets('lab: reconnect re-fetches once for the selection made while offline; the section returns', (tester) async {
      final net = FakeConnectivitySource();
      final repo = await _pump(tester, AppRoutes.strategyLab, net);
      final previews = repo.previews.length;
      await _go(tester, net, NetworkStatus.offline);
      await tester.tap(find.widgetWithText(ChoiceChip, '4h'));
      await tester.pumpAndSettle();
      expect(repo.previews.length, previews);

      await _go(tester, net, NetworkStatus.online);
      await tester.pump(kLabRefreshDebounce);
      await tester.pumpAndSettle();
      expect(repo.previews.length, previews + 1);
      expect(repo.previews.last.timeframe, Timeframe.h4);
      expect(_eyebrow('Current signal'), findsOneWidget);
      expect(find.text(_offlineLine), findsNothing);
      expect(tester.widget<AppButton>(find.widgetWithText(AppButton, 'Run backtest')).onPressed, isNotNull);
    });

    testWidgets('quick on / off flips = one request after the last "on"', (tester) async {
      final net = FakeConnectivitySource();
      final repo = await _pump(tester, AppRoutes.signals, net);
      final previews = repo.previews.length;
      final lists = _count(repo, 'list');
      for (var i = 0; i < 3; i++) {
        await _go(tester, net, NetworkStatus.offline);
        await tester.pump(const Duration(milliseconds: 300));
        await _go(tester, net, NetworkStatus.online);
        await tester.pump(const Duration(milliseconds: 500));
      }
      expect(repo.previews.length, previews, reason: 'nothing while flipping');
      await tester.pump(kLabRefreshDebounce);
      await tester.pumpAndSettle();
      expect(repo.previews.length, previews + 1);
      expect(_count(repo, 'list'), lists + 1);
      expect(_inCard(find.text('Buy')), findsOneWidget);
    });

    testWidgets('app resume re-fetches once (after the debounce); resume while offline asks nothing', (tester) async {
      final net = FakeConnectivitySource();
      final repo = await _pump(tester, AppRoutes.signals, net);
      final previews = repo.previews.length;
      final lists = _count(repo, 'list');

      await _backgroundAndResume(tester);
      await _backgroundAndResume(tester);
      expect(repo.previews.length, previews);
      await tester.pump(kLabRefreshDebounce);
      await tester.pumpAndSettle();
      expect(repo.previews.length, previews + 1, reason: 'two quick resumes = one request');
      expect(_count(repo, 'list'), lists + 1);
      expect(_inCard(find.text('Buy')), findsOneWidget);

      await _go(tester, net, NetworkStatus.offline);
      await _backgroundAndResume(tester);
      await tester.pump(kLabRefreshDebounce * 2);
      await tester.pumpAndSettle();
      expect(repo.previews.length, previews + 1);
      expect(_count(repo, 'list'), lists + 1);
      expect(_inCard(find.text('Buy')), findsNothing);
    });
  });

  group('other server parts of the lab follow the same rule (R7c3)', () {
    testWidgets('strategy list: local fallback asks the server once on reconnect; a server list is kept', (tester) async {
      final net = FakeConnectivitySource();
      final repo = FakeStrategyLabRepository(
        catalogError: const ApiException(ApiErrorKind.server),
        previewReply: previewJson(lastBar: _lastBar),
      );
      await _pump(tester, AppRoutes.strategyLab, net, repo: repo);
      expect(_count(repo, 'catalog'), 1);
      final c = ProviderScope.containerOf(tester.element(find.byType(StrategyLabScreen)));
      expect(c.read(strategyCatalogProvider).value!.fromServer, isFalse);

      repo.catalogError = null;
      await _go(tester, net, NetworkStatus.offline);
      await tester.pump(const Duration(minutes: 1));
      expect(_count(repo, 'catalog'), 1, reason: 'no request offline');

      await _go(tester, net, NetworkStatus.online);
      await tester.pump(kLabRefreshDebounce);
      await tester.pumpAndSettle();
      expect(_count(repo, 'catalog'), 2);
      expect(c.read(strategyCatalogProvider).value!.fromServer, isTrue);

      await _go(tester, net, NetworkStatus.offline);
      await _go(tester, net, NetworkStatus.online);
      await tester.pump(kLabRefreshDebounce);
      await tester.pumpAndSettle();
      expect(_count(repo, 'catalog'), 2, reason: 'the server list does not change in a session');
    });

    testWidgets('past backtests: kept offline, no request; nothing loaded = calm offline line; reconnect = one request', (tester) async {
      final net = FakeConnectivitySource();
      final repo = await _pump(tester, AppRoutes.strategyLab, net);
      expect(find.byType(PastBacktestRow), findsOneWidget);
      final lists = _count(repo, 'list');

      await _go(tester, net, NetworkStatus.offline);
      await tester.pumpAndSettle();
      expect(find.byType(PastBacktestRow), findsOneWidget, reason: 'stored results stay');
      expect(_count(repo, 'list'), lists);

      // بُني من جديد وهو offline = سطر هادي، ولا طلب، ولا "Try again"
      ProviderScope.containerOf(tester.element(find.byType(StrategyLabScreen))).invalidate(pastBacktestsProvider);
      await tester.pumpAndSettle();
      expect(find.text(_pastOfflineLine), findsOneWidget);
      expect(find.text('Couldn’t load your past backtests.'), findsNothing);
      expect(_count(repo, 'list'), lists);

      await _go(tester, net, NetworkStatus.online);
      await tester.pump(kLabRefreshDebounce);
      await tester.pumpAndSettle();
      expect(_count(repo, 'list'), lists + 1);
      expect(find.text(_pastOfflineLine), findsNothing);
      expect(find.byType(PastBacktestRow), findsOneWidget);
    });

    testWidgets('past backtests offline line in Arabic', (tester) async {
      final net = FakeConnectivitySource();
      await _pump(tester, AppRoutes.strategyLab, net, locale: 'ar');
      await _go(tester, net, NetworkStatus.offline);
      ProviderScope.containerOf(tester.element(find.byType(StrategyLabScreen))).invalidate(pastBacktestsProvider);
      await tester.pumpAndSettle();
      expect(find.text('أنت غير متصل. ستظهر اختباراتك السابقة عند عودة الاتصال.'), findsOneWidget);
      expect(find.text('أنت غير متصل. الاختبارات تحتاج إلى اتصال.'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('running backtest: polling stops offline; reconnect = one poll at once, backoff restarts', (tester) async {
      final net = FakeConnectivitySource();
      final repo = FakeStrategyLabRepository(runs: {
        'bt-1': [
          backtestJson(status: 'running', progress: 30),
          backtestJson(status: 'running', progress: 50),
          backtestJson(status: 'running', progress: 70),
          backtestJson(metrics: fullMetrics),
        ],
      });
      final c = ProviderContainer(overrides: [...strategyLabOverrides(repo), connectivityOverride(net)]);
      final sub = c.listen(backtestJobProvider('bt-1'), (_, __) {});
      await tester.pump();
      expect(repo.reads('bt-1'), 1);

      net.emit(NetworkStatus.offline);
      await tester.pump();
      await tester.pump(const Duration(minutes: 2));
      expect(repo.reads('bt-1'), 1, reason: 'no poll offline');
      expect(c.read(backtestJobProvider('bt-1')).value!.progress, 30, reason: 'last state kept');
      await expectLater(c.read(backtestJobProvider('bt-1').notifier).cancel(), throwsA(isA<ApiException>()));
      expect(repo.calls.where((s) => s.startsWith('cancel')), isEmpty, reason: 'cancel offline sends nothing');

      net.emit(NetworkStatus.online);
      await tester.pump();
      await tester.pump(kLabRefreshDebounce);
      await tester.pump();
      expect(repo.reads('bt-1'), 2, reason: 'one poll at once after the debounce');
      expect(c.read(backtestJobProvider('bt-1')).value!.progress, 50);
      await tester.pump(const Duration(seconds: 2));
      expect(repo.reads('bt-1'), 3, reason: 'backoff restarts at 2 s');

      await tester.pump(const Duration(seconds: 3));
      expect(c.read(backtestJobProvider('bt-1')).value!.status, BacktestStatus.completed);
      final done = repo.reads('bt-1');
      net.emit(NetworkStatus.offline);
      await tester.pump();
      net.emit(NetworkStatus.online);
      await tester.pump();
      await tester.pump(kLabRefreshDebounce * 2);
      expect(repo.reads('bt-1'), done, reason: 'a finished backtest is not asked again');

      sub.close();
      c.dispose();
      await tester.pump(const Duration(milliseconds: 1));
    });

    testWidgets('trades "Show more" offline sends nothing and keeps "Try again"', (tester) async {
      final net = FakeConnectivitySource();
      final repo = FakeStrategyLabRepository(tradesTotal: 120);
      final c = ProviderContainer(overrides: [...strategyLabOverrides(repo), connectivityOverride(net)]);
      final conn = c.listen(labConnectionProvider, (_, __) {});
      final sub = c.listen(backtestTradesProvider('bt-1'), (_, __) {});
      await tester.pump();
      expect(c.read(backtestTradesProvider('bt-1')).value!.items, hasLength(kBacktestTradesPage));
      net.emit(NetworkStatus.offline);
      await tester.pump();
      await c.read(backtestTradesProvider('bt-1').notifier).loadMore();
      expect(repo.calls.where((s) => s.startsWith('trades')), hasLength(1));
      expect(c.read(backtestTradesProvider('bt-1')).value!.moreFailed, isTrue);
      sub.close();
      conn.close();
      c.dispose();
      await tester.pump(const Duration(milliseconds: 1));
    });
  });
}
