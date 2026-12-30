// H4a: حالات تنبيه السعر Active → Triggered → Expired (State pattern)، "Set
// again"، Undo بيرجّع الحالة السابقة، وأقسام Active / History بالواجهة. G1: الفحص
// على النبضات والانتهاء بالتطبيق انحذفوا (التنبيهات على الخادم بس، وهو بيفحص).

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/storage/preferences_provider.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/features/alerts/data/alerts_repository.dart';
import 'package:trading_app/features/alerts/models/price_alert.dart';
import 'package:trading_app/features/alerts/view_models/alerts_view_model.dart';
import 'package:trading_app/features/alerts/widgets/alerts_section.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/home/views/home_screen.dart';
import 'package:trading_app/features/notifications/views/notifications_screen.dart';

import '../../helpers/fake_alerts.dart';
import '../../helpers/test_app.dart';

PriceAlert alertOf(
  String id, {
  String symbol = 'XAU/USD',
  AlertCondition condition = AlertCondition.crossesAbove,
  double value = 2400,
  AlertStatus status = AlertStatus.active,
  Duration age = const Duration(hours: 1),
  DateTime? expiresAt,
  DateTime? triggeredAt,
  double? triggeredPrice,
  bool armed = true,
  String? note,
}) =>
    PriceAlert(
      id: id,
      symbol: symbol,
      condition: condition,
      value: value,
      status: status,
      createdAt: kTestNow.subtract(age),
      expiresAt: expiresAt,
      lastTriggeredAt: triggeredAt,
      triggeredPrice: triggeredPrice,
      armed: armed,
      note: note,
    );

Quote q(String symbol, double price, [DateTime? at]) =>
    Quote(symbol: symbol, price: price, reference: price, time: at ?? kTestNow);

/// G1: التنبيهات المحفوظة = خادم بالذاكرة (test/helpers/fake_alerts.dart)
List<Override> storedAlerts(List<PriceAlert> list, {DateTime Function()? clock}) => [
      alertsRepositoryProvider.overrideWith(
        (ref) => FakeAlertsRepository(clock: clock ?? () => kTestNow, rows: [for (final a in list) PriceAlertDto.toJson(a)]),
      ),
    ];

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('state machine', () {
    test('allowed transitions only: Active ⇄ Paused, Active → Triggered, Active/Paused → Expired', () {
      expect(AlertStatus.active.next, {AlertStatus.paused, AlertStatus.triggered, AlertStatus.expired});
      expect(AlertStatus.paused.next, {AlertStatus.active, AlertStatus.expired});
      expect(AlertStatus.triggered.next, isEmpty);
      expect(AlertStatus.expired.next, isEmpty);
      expect(AlertStatus.paused.canMoveTo(AlertStatus.triggered), isFalse, reason: 'a paused alert never fires');

      final a = alertOf('a');
      final fired = a.moveTo(AlertStatus.triggered, at: kTestNow, price: 1.1002)!;
      expect(fired.state, isA<AlertTriggered>());
      expect(fired.lastTriggeredAt, kTestNow);
      expect(fired.triggeredPrice, 1.1002);
      expect(fired.moveTo(AlertStatus.triggered), isNull, reason: 'never twice');
      expect(fired.moveTo(AlertStatus.active), isNull);
      expect(a.moveTo(AlertStatus.expired)!.moveTo(AlertStatus.triggered), isNull, reason: 'expired never fires');
    });

    test('each state owns its actions: pause/resume only Active/Paused, Set again only Triggered, delete everywhere', () {
      expect(alertOf('a').state.actions, {AlertAction.pause, AlertAction.delete});
      expect(alertOf('a', status: AlertStatus.paused).state.actions, {AlertAction.resume, AlertAction.delete});
      expect(alertOf('a', status: AlertStatus.triggered, triggeredAt: kTestNow).state.actions,
          {AlertAction.setAgain, AlertAction.delete});
      expect(alertOf('a', status: AlertStatus.expired).state.actions, {AlertAction.delete});
    });

    test('crossing and reactsTo: rising ≥ level, falling ≤ level; unarmed waits for the start side', () {
      final up = alertOf('u', value: 1.1);
      expect(up.crossedBy(1.0999), isFalse);
      expect(up.crossedBy(1.1), isTrue);
      final down = alertOf('d', condition: AlertCondition.crossesBelow, value: 1.1);
      expect(down.crossedBy(1.1001), isFalse);
      expect(down.crossedBy(1.0999), isTrue);
      final waiting = alertOf('w', value: 1.1, armed: false);
      expect(waiting.reactsTo(1.2), isFalse, reason: 'still past the level: no fire');
      expect(waiting.reactsTo(1.05), isTrue, reason: 'back on the start side: arm');
      expect(alertOf('p', status: AlertStatus.paused).reactsTo(1.2), isFalse);
    });

    test('splitAlerts: Active (incl. paused, newest first) then History (newest event first)', () {
      final split = splitAlerts([
        alertOf('old-active', age: const Duration(hours: 5)),
        alertOf('t-old', status: AlertStatus.triggered, triggeredAt: kTestNow.subtract(const Duration(hours: 3))),
        alertOf('paused', status: AlertStatus.paused, age: const Duration(minutes: 5)),
        alertOf('expired', status: AlertStatus.expired, expiresAt: kTestNow.subtract(const Duration(hours: 1))),
        alertOf('t-new', status: AlertStatus.triggered, triggeredAt: kTestNow.subtract(const Duration(minutes: 30))),
      ]);
      expect(split.active.map((a) => a.id), ['paused', 'old-active']);
      expect(split.history.map((a) => a.id), ['t-new', 'expired', 't-old']);
    });

    test('Set again: same level, direction and note; waits for a new cross when the price is past it', () {
      final fired = alertOf('t',
          value: 1.1,
          note: 'breakout',
          status: AlertStatus.triggered,
          triggeredAt: kTestNow,
          expiresAt: kTestNow.add(const Duration(days: 6)),
          age: const Duration(days: 1));
      final later = kTestNow.add(const Duration(hours: 2));
      final again = AlertDraft.again(fired, now: later, current: 1.1003);
      expect(again.condition, AlertCondition.crossesAbove);
      expect(again.value, 1.1);
      expect(again.note, 'breakout');
      expect(again.expiresAt, later.add(const Duration(days: 7)), reason: 'same length of time');
      expect(again.armed, isFalse);
      expect(AlertDraft.again(fired, now: later, current: 1.09).armed, isTrue);
      expect(AlertDraft.again(alertOf('x', status: AlertStatus.triggered), now: later).armed, isFalse,
          reason: 'unknown price: wait for the start side');
    });

    test('DTO: H4a fields round trip; legacy rows derive the state; unknown status is dropped', () {
      final a = alertOf('a',
          status: AlertStatus.triggered,
          triggeredAt: kTestNow,
          triggeredPrice: 1.10012,
          expiresAt: kTestNow.add(const Duration(days: 1)),
          armed: false);
      expect(PriceAlertDto(Json(PriceAlertDto.toJson(a))).toDomain(), a);
      final legacy = {
        'id': 'l',
        'instrument': {'symbol': 'EUR/USD'},
        'condition': 'crosses_above',
        'value': 1.1,
        'created_at': '2026-10-19T10:00:00Z',
      };
      expect(PriceAlertDto(Json({...legacy, 'is_active': true})).toDomain()!.status, AlertStatus.active);
      expect(PriceAlertDto(Json({...legacy, 'is_active': false})).toDomain()!.status, AlertStatus.paused);
      expect(PriceAlertDto(Json({...legacy, 'status': 'snoozed'})).toDomain(), isNull);
      final body = PriceAlertDto.createBody(
          AlertDraft(symbol: 'EUR/USD', condition: AlertCondition.crossesAbove, value: 1.1, expiresAt: kTestNow));
      expect(body['expires_at'], kTestNow.toIso8601String());
      expect(body['repeat'], 'once');
    });
  });

  group('AlertsViewModel', () {
    late ProviderContainer c;

    Future<void> setUpWith(List<PriceAlert> alerts) async {
      SharedPreferences.setMockInitialValues({});
      final prefs = await SharedPreferences.getInstance();
      c = ProviderContainer(overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        connectivityOverride(),
        alertsClockProvider.overrideWithValue(() => kTestNow),
        ...storedAlerts(alerts),
      ]);
      addTearDown(c.dispose);
      c.listen(alertsViewModelProvider, (_, __) {});
      await c.read(alertsViewModelProvider.future);
    }

    AlertsViewModel vm() => c.read(alertsViewModelProvider.notifier);
    PriceAlert byId(String id) => c.read(alertsViewModelProvider).requireValue.firstWhere((a) => a.id == id);

    test('Undo of a delete restores a paused alert as paused; an expired one cannot come back as it was', () async {
      await setUpWith([
        alertOf('p', status: AlertStatus.paused),
        alertOf('e', status: AlertStatus.expired, expiresAt: kTestNow.subtract(const Duration(days: 1))),
      ]);
      final before = byId('p');
      expect(await vm().undoRemove((await vm().remove('p'))!), isTrue);
      expect(byId('p'), before);
      expect(await vm().undoRemove((await vm().remove('e'))!), isFalse);
      expect(c.read(alertsViewModelProvider).requireValue.where((a) => a.id == 'e'), isEmpty);
    });

    test('Set again: a new Active alert, the triggered one stays in History', () async {
      await setUpWith([
        alertOf('a',
            value: 2400,
            status: AlertStatus.triggered,
            triggeredAt: kTestNow.subtract(const Duration(minutes: 5)),
            triggeredPrice: 2400.2),
      ]);
      final again = (await vm().setAgain(byId('a'), current: q('XAU/USD', 2400.2)))!;
      expect(again.id, isNot('a'));
      expect(again.status, AlertStatus.active);
      expect(again.value, 2400);
      expect(again.condition, AlertCondition.crossesAbove);
      expect(again.armed, isFalse, reason: 'the price is past the level: waits for a new cross (server side)');
      expect(byId('a').status, AlertStatus.triggered);
      expect(await vm().setAgain(byId('a').moveTo(AlertStatus.expired) ?? alertOf('x', status: AlertStatus.expired)),
          isNull, reason: 'only a triggered alert can be set again');
    });
  });

  group('screens', () {
    // G1: gold only (five alerts, one per state / level)
    final history = [
      alertOf('active', value: 2450, expiresAt: kTestNow.add(const Duration(days: 1))),
      alertOf('paused', condition: AlertCondition.crossesBelow, value: 2300, status: AlertStatus.paused),
      alertOf('t-new',
          value: 2400,
          status: AlertStatus.triggered,
          triggeredAt: kTestNow.subtract(const Duration(minutes: 30)),
          triggeredPrice: 2400.55),
      alertOf('expired', value: 2700, status: AlertStatus.expired, expiresAt: kTestNow.subtract(const Duration(hours: 1))),
      alertOf('t-old',
          condition: AlertCondition.crossesBelow,
          value: 2350,
          status: AlertStatus.triggered,
          triggeredAt: kTestNow.subtract(const Duration(hours: 3)),
          triggeredPrice: 2349.87),
    ];

    Future<void> pumpAlerts(
      WidgetTester tester, {
      String locale = 'en',
      String theme = 'light',
      double height = 1600,
      List<Override> overrides = const [],
    }) async {
      usePhoneSize(tester, height: height);
      await tester.pumpWidget(await testScope(
        const TestApp(home: NotificationsScreen()),
        locale: locale,
        prefs: {themeModeStorageKey: theme},
        overrides: [...storedAlerts(history), ...overrides],
      ));
      await tester.pumpAndSettle();
      await tester.tap(find.text(locale == 'en' ? 'Alerts · 2' : 'التنبيهات · 2'));
      await tester.pumpAndSettle();
    }

    testWidgets('Notifications → Alerts: Active section, then History newest first; count = active only',
        (tester) async {
      await pumpAlerts(tester);
      expect(top(tester, find.text('Active alerts')), lessThan(top(tester, find.text('Alert history'))));
      expect(top(tester, find.textContaining('XAU/USD · Rises to 2450.00')), lessThan(top(tester, find.text('Alert history'))));
      expect(top(tester, find.textContaining('XAU/USD · Falls to 2300.00')), lessThan(top(tester, find.text('Alert history'))));
      final newest = top(tester, find.textContaining('XAU/USD · Rises to 2400.00'));
      final expired = top(tester, find.textContaining('XAU/USD · Rises to 2700.00'));
      final oldest = top(tester, find.textContaining('XAU/USD · Falls to 2350.00'));
      expect(top(tester, find.text('Alert history')), lessThan(newest));
      expect(newest, lessThan(expired));
      expect(expired, lessThan(oldest));

      expect(find.textContaining('Triggered at 2400.55'), findsOneWidget);
      expect(find.textContaining('Triggered at 2349.87'), findsOneWidget);
      expect(find.textContaining('Expired ·'), findsOneWidget);
      expect(find.textContaining('Active · Until '), findsOneWidget);
      expect(find.text('Set again'), findsNWidgets(2));
      expect(find.byTooltip('Pause'), findsOneWidget);
      expect(find.byTooltip('Resume'), findsOneWidget);
    });

    testWidgets('semantics: the state is part of each row ("Active", "Triggered at …", "Expired")', (tester) async {
      final handle = tester.ensureSemantics();
      await pumpAlerts(tester);
      expect(find.bySemanticsLabel(RegExp(r'^XAU/USD · Rises to 2450\.00, Active\. Until ')), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'^XAU/USD · Rises to 2400\.00, Triggered at 2400\.55\. ')), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'^XAU/USD · Rises to 2700\.00, Expired\. ')), findsOneWidget);
      expect(find.bySemanticsLabel(RegExp(r'^XAU/USD · Falls to 2300\.00, Paused')), findsOneWidget);
      handle.dispose();
    });

    testWidgets('Set again → a new Active alert; the triggered one stays in History', (tester) async {
      await pumpAlerts(tester);
      await tester.tap(find.text('Set again').first);
      await tester.pumpAndSettle();
      expect(find.text('Alert set: XAU/USD at 2400.00'), findsOneWidget);
      expect(find.text('Alerts · 3'), findsOneWidget);
      expect(find.textContaining('XAU/USD · Rises to 2400.00'), findsNWidgets(2));
      expect(find.textContaining('Triggered at 2400.55'), findsOneWidget);
    });

    testWidgets('delete from History + Undo: a triggered alert cannot come back as it was (never a fresh Active)', (tester) async {
      await pumpAlerts(tester);
      await tester.drag(find.textContaining('XAU/USD · Rises to 2400.00'), const Offset(-600, 0));
      await tester.pumpAndSettle();
      expect(find.textContaining('XAU/USD · Rises to 2400.00'), findsNothing);
      await tester.tap(find.text('Undo'));
      await tester.pumpAndSettle();
      expect(find.text("Couldn't restore the alert as it was."), findsOneWidget);
      expect(find.textContaining('XAU/USD · Rises to 2400.00'), findsNothing);
    });

    testWidgets('only History left: the Active heading says there are none', (tester) async {
      usePhoneSize(tester, height: 1400);
      await tester.pumpWidget(await testScope(
        const TestApp(home: NotificationsScreen()),
        overrides: storedAlerts([history[2]]),
      ));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Alerts'));
      await tester.pumpAndSettle();
      expect(find.text('No active alerts.'), findsOneWidget);
      expect(find.text('Alert history'), findsOneWidget);
    });

    testWidgets('offline: the Alerts list says why alerts are not checked', (tester) async {
      await pumpAlerts(tester, overrides: [connectivityOverride(FakeConnectivitySource(NetworkStatus.offline))]);
      expect(find.text('You’re offline. Alerts are checked again when prices update.'), findsOneWidget);
    });

    for (final (locale, theme) in [('en', 'light'), ('ar', 'dark'), ('en', 'dark'), ('ar', 'light')]) {
      testWidgets('largest font ($locale, $theme): sections fit, nothing cut off, actions ≥ 48 dp', (tester) async {
        useLargeText(tester);
        await pumpAlerts(tester, locale: locale, theme: theme, height: 3600);
        expect(tester.takeException(), isNull);
        final rows = find.descendant(of: find.byType(AlertRow), matching: find.byType(RichText));
        expect(rows, findsWidgets);
        for (final element in rows.evaluate()) {
          final paragraph = element.renderObject! as RenderParagraph;
          expect(paragraph.didExceedMaxLines, isFalse, reason: '"${paragraph.text.toPlainText()}" is cut off');
        }
        for (final button in [...find.byType(TextButton).evaluate(), ...find.byType(IconButton).evaluate()]) {
          final size = tester.getSize(find.byWidget(button.widget));
          expect(size.width, greaterThanOrEqualTo(48));
          expect(size.height, greaterThanOrEqualTo(48));
        }
        if (locale == 'ar') {
          expect(find.textContaining('تم التنبيه عند 2400.55'), findsOneWidget);
          expect(find.text('اضبطه مجددًا'), findsNWidgets(2));
          expect(Directionality.of(tester.element(find.byType(AlertRow).first)), TextDirection.rtl);
        }
      });
    }

    // G2: "Set alert" is on Home (the gold screen); the alert list lives in
    // Notifications → Alerts only (the Market screen's own section is gone)
    testWidgets('Home: Set alert with a 1 week expiry → Active in Notifications → Alerts', (tester) async {
      usePhoneSize(tester, height: 2600);
      await tester.pumpWidget(await testScope(
        const TestApp(home: HomeScreen()),
        overrides: storedAlerts([history[2], history[3], history[4]]),
      ));
      await tester.pumpAndSettle();
      expect(find.text('Alert history'), findsNothing, reason: 'Home shows no alert list');

      await tester.tap(find.byTooltip('Set alert'));
      await tester.pumpAndSettle();
      expect(find.text('No expiry'), findsOneWidget);
      await tester.tap(find.text('1 week'));
      await tester.pumpAndSettle();
      expect(tester.widget<ChoiceChip>(find.widgetWithText(ChoiceChip, '1 week')).selected, isTrue);
      await tester.tap(find.text('Create alert'));
      await tester.pumpAndSettle();

      final container = ProviderScope.containerOf(tester.element(find.byType(HomeScreen)));
      final created = container
          .read(alertsViewModelProvider)
          .requireValue
          .firstWhere((a) => a.symbol == 'XAU/USD' && a.status == AlertStatus.active);
      expect(created.expiresAt, kTestNow.add(const Duration(days: 7)));

      await tester.tap(find.byIcon(Icons.notifications_none_rounded));
      await tester.pumpAndSettle();
      await tester.tap(find.textContaining(RegExp(r'^Alerts')).first);
      await tester.pumpAndSettle();
      expect(find.text('Active alerts'), findsOneWidget);
      expect(top(tester, find.text('Active alerts')), lessThan(top(tester, find.text('Alert history'))));
      expect(find.textContaining('Active · Until '), findsOneWidget);
    });
  });
}

double top(WidgetTester tester, Finder f) => tester.getTopLeft(f).dy;
