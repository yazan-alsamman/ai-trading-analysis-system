// R7a3: the "Live" pill of a real instrument means "the market is open and
// prices are flowing", not "the socket is connected". One MarketStatus
// (session + socket + price age) on the Market screen, the Signals header and
// the Home row. Fixed / moving clocks only; fake Dio only, never the network.

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/app/router/app_routes.dart';
import 'package:trading_app/core/data/app_lifecycle.dart';
import 'package:trading_app/core/network/api_providers.dart';
import 'package:trading_app/core/network/realtime_client.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/theme/theme_context.dart';
import 'package:trading_app/core/theme/theme_mode_provider.dart';
import 'package:trading_app/core/widgets/direction_text.dart';
import 'package:trading_app/core/widgets/price_flash.dart';
import 'package:trading_app/features/home/widgets/watchlist_row.dart';
import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/data/market_dtos.dart';
import 'package:trading_app/features/markets/data/market_providers.dart';
import 'package:trading_app/features/markets/data/market_status.dart';
import 'package:trading_app/features/markets/models/instrument_catalog.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/markets/models/market_session.dart';
import 'package:trading_app/features/markets/views/market_screen.dart';
import 'package:trading_app/features/markets/widgets/feed_status_pill.dart';
import 'package:trading_app/features/markets/widgets/market_status_pill.dart';
import 'package:trading_app/features/signals/widgets/ai_setups_section.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/test_app.dart';

const _gold = 'XAU/USD';

/// FxPro XAU/USD as docs/instruments.md stores it (New York wall times)
const Map<String, Object?> _fxproJson = {
  'tz': 'America/New_York',
  'week_open': {'day': 'sun', 'time': '18:00'},
  'week_close': {'day': 'fri', 'time': '16:55'},
  'daily_breaks': [
    {'start': '16:55', 'end': '18:00'},
  ],
  'holidays': [],
};

final SessionCalendar _fxpro = SessionCalendar.tryParse(_fxproJson)!;

/// Saturday 17 Oct 2026 12:00 UTC (gold closed; opens Sunday 18 Oct 22:00 UTC)
final _saturday = DateTime.utc(2026, 10, 17, 12);
final _sundayOpen = DateTime.utc(2026, 10, 18, 22);

const _weekdaysEn = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];
const _weekdaysAr = ['الاثنين', 'الثلاثاء', 'الأربعاء', 'الخميس', 'الجمعة', 'السبت', 'الأحد'];

/// "Sunday 22:00" of [utc] in the DEVICE zone (computed here, not by the app)
String _deviceTime(DateTime utc, {String locale = 'en'}) {
  final local = utc.toLocal();
  final day = (locale == 'ar' ? _weekdaysAr : _weekdaysEn)[local.weekday - 1];
  return '$day ${local.hour.toString().padLeft(2, '0')}:${local.minute.toString().padLeft(2, '0')}';
}

/// Gold real (fake server id) with an optional server calendar; the rest simulated.
final class _CalendarResolver implements InstrumentResolver {
  const _CalendarResolver(this.calendar);

  final SessionCalendar? calendar;

  @override
  Future<List<ResolvedInstrument>> resolve() async => [
        for (final entry in kInstrumentCatalog)
          if (entry.symbol == _gold)
            ResolvedInstrument(symbol: _gold, id: 'srv-gold', precision: 2, isReal: true, sessionCalendar: calendar)
          else
            ResolvedInstrument.simulated(entry),
      ];
}

final class _Active extends AppActiveNotifier {
  @override
  bool build() => true;

  void set(bool value) => state = value;
}

final _socket = StateProvider<RealtimeState?>((ref) => null);
final _lastPrice = StateProvider<DateTime?>((ref) => null);

/// The status inputs, each one controllable: calendar, socket, last price time, clock.
List<Override> _statusOverrides({SessionCalendar? calendar, required DateTime Function() now}) => [
      instrumentResolverProvider.overrideWithValue(_CalendarResolver(calendar)),
      appActiveProvider.overrideWith(_Active.new),
      realtimeStateProvider.overrideWith((ref) => ref.watch(_socket)),
      quoteProvider.overrideWith((ref, symbol) {
        final t = ref.watch(_lastPrice);
        if (t == null || symbol != _gold) return null;
        return Quote(symbol: symbol, price: 2650, reference: 2600, time: t);
      }),
      marketNowProvider.overrideWithValue(now),
    ];

Future<ProviderContainer> _container({SessionCalendar? calendar, required DateTime now}) async {
  final c = ProviderContainer(overrides: _statusOverrides(calendar: calendar, now: () => now));
  addTearDown(c.dispose);
  await c.read(resolvedInstrumentsProvider.future);
  return c;
}

/// Shows the gold MarketStatusPill (or "none")
class _Probe extends ConsumerWidget {
  const _Probe();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final status = ref.watch(marketStatusProvider(_gold));
    return Center(child: status == null ? const Text('none') : MarketStatusPill(status: status));
  }
}

Future<ProviderContainer> _pumpProbe(
  WidgetTester tester, {
  required DateTime Function() now,
  SessionCalendar? calendar,
  String locale = 'en',
}) async {
  await tester.pumpWidget(await testScope(
    const TestApp(home: _Probe()),
    locale: locale,
    overrides: _statusOverrides(calendar: calendar, now: now),
  ));
  await tester.pumpAndSettle();
  return ProviderScope.containerOf(tester.element(find.byType(_Probe)));
}

/// Signals tab with real gold (AI setups on, following) at [now]
Future<void> _pumpSignals(
  WidgetTester tester,
  DateTime now, {
  String locale = 'en',
  String theme = 'light',
  double height = 2400,
}) async {
  usePhoneSize(tester, height: height);
  await tester.pumpWidget(await testScope(
    const TestApp(initialRoute: AppRoutes.signals),
    locale: locale,
    prefs: {themeModeStorageKey: theme},
    overrides: [
      ...aiSetupsOverrides(FakeAiSetupsServer(follows: {kTestGoldId})),
      marketNowProvider.overrideWithValue(() => now),
    ],
  ));
  await tester.pumpAndSettle();
}

MarketStatus _pillIn(WidgetTester tester, Finder scope) =>
    tester.widget<MarketStatusPill>(find.descendant(of: scope, matching: find.byType(MarketStatusPill))).status;

Future<void> _openMarketFromHeader(WidgetTester tester) async {
  final price = find.descendant(of: find.byType(AiInstrumentHeaderCard), matching: find.byType(PriceFlash));
  await tester.tap(price);
  await tester.pumpAndSettle();
  expect(find.byType(MarketScreen), findsOneWidget);
}

void main() {
  // ── Local rule (pure) ───────────────────────────────────────

  group('local rule: gold closed Fri 21:55 UTC → Sun 22:00 UTC', () {
    final gold = localSessionCalendar(_gold)!;

    test('Friday 21:54 open (until 21:54:59), 21:55 closed', () {
      expect(marketSessionAt(gold, DateTime.utc(2026, 12, 11, 21, 54)).open, isTrue);
      expect(marketSessionAt(gold, DateTime.utc(2026, 12, 11, 21, 54, 59)).open, isTrue);
      expect(marketSessionAt(gold, DateTime.utc(2026, 12, 11, 21, 54)).nextChange, DateTime.utc(2026, 12, 11, 21, 55));
      expect(marketSessionAt(gold, DateTime.utc(2026, 12, 11, 21, 55)).open, isFalse);
    });

    test('the reported bug: Friday 22:11 UTC (Saturday 01:11 Damascus) is closed', () {
      final s = marketSessionAt(gold, DateTime.utc(2026, 12, 11, 22, 11));
      expect(s.open, isFalse);
      expect(s.nextOpen, DateTime.utc(2026, 12, 13, 22));
    });

    test('Saturday closed all day; next open Sunday 22:00 UTC', () {
      for (final h in [0, 12, 23]) {
        final s = marketSessionAt(gold, DateTime.utc(2026, 12, 12, h, 30));
        expect(s.open, isFalse, reason: '$h:30');
        expect(s.nextOpen, DateTime.utc(2026, 12, 13, 22));
      }
    });

    test('Sunday 21:59 closed, 22:00 open (next change = Friday 21:55)', () {
      expect(marketSessionAt(gold, DateTime.utc(2026, 12, 13, 21, 59)).open, isFalse);
      final open = marketSessionAt(gold, DateTime.utc(2026, 12, 13, 22));
      expect(open.open, isTrue);
      expect(open.nextOpen, isNull);
      expect(open.nextChange, DateTime.utc(2026, 12, 18, 21, 55));
    });

    test('mid-week open with no daily break (HANDOFF records none); a local clock gives the same answer', () {
      expect(marketSessionAt(gold, DateTime.utc(2026, 12, 9, 22, 30)).open, isTrue, reason: 'no invented break');
      expect(marketSessionAt(gold, DateTime.utc(2026, 12, 11, 22, 11).toLocal()).open, isFalse);
    });

    test('the local rule exists for gold only', () {
      expect(localSessionCalendar('xau/usd'), same(kLocalGoldSession));
      expect(localSessionCalendar('EUR/USD'), isNull);
    });
  });

  // ── Server calendar (pure) ──────────────────────────────────

  group('server session_calendar (docs/instruments.md)', () {
    test('FxPro winter (EST): Fri 21:54 open / 21:55 closed; Sun 22:00 closed / 23:00 open; daily break 21:55–23:00', () {
      expect(_fxpro.isOpenAt(DateTime.utc(2026, 12, 11, 21, 54)), isTrue);
      expect(_fxpro.isOpenAt(DateTime.utc(2026, 12, 11, 21, 55)), isFalse);
      expect(_fxpro.isOpenAt(DateTime.utc(2026, 12, 13, 22)), isFalse);
      expect(_fxpro.isOpenAt(DateTime.utc(2026, 12, 13, 23)), isTrue);
      expect(_fxpro.isOpenAt(DateTime.utc(2026, 12, 8, 22)), isFalse, reason: 'Tuesday daily break');
      expect(_fxpro.isOpenAt(DateTime.utc(2026, 12, 8, 23)), isTrue);
      expect(marketSessionAt(_fxpro, DateTime.utc(2026, 12, 12, 12)).nextOpen, DateTime.utc(2026, 12, 13, 23));
    });

    test('FxPro summer (EDT): Fri 20:55 UTC closed, Sun 22:00 UTC open, break 20:55–22:00', () {
      expect(_fxpro.isOpenAt(DateTime.utc(2026, 7, 10, 20, 54)), isTrue);
      expect(_fxpro.isOpenAt(DateTime.utc(2026, 7, 10, 20, 55)), isFalse);
      expect(_fxpro.isOpenAt(DateTime.utc(2026, 7, 12, 21, 59)), isFalse);
      expect(_fxpro.isOpenAt(DateTime.utc(2026, 7, 12, 22)), isTrue);
      expect(_fxpro.isOpenAt(DateTime.utc(2026, 7, 14, 21)), isFalse, reason: 'daily break');
    });

    test('DST change weekends (docs): Fri 30 Oct closes 20:55 UTC, Sun 1 Nov opens 23:00 UTC', () {
      expect(_fxpro.isOpenAt(DateTime.utc(2026, 10, 30, 20, 55)), isFalse);
      expect(marketSessionAt(_fxpro, DateTime.utc(2026, 10, 31, 12)).nextOpen, DateTime.utc(2026, 11, 1, 23));
    });

    test('holidays: a whole local date and a local start / end', () {
      final cal = SessionCalendar.tryParse({
        ..._fxproJson,
        'holidays': [
          {'name': 'Thanksgiving', 'date': '2026-11-26'},
          {'name': 'Early close', 'start': '2026-12-24T13:00', 'end': '2026-12-24T18:00'},
        ],
      })!;
      expect(cal.isOpenAt(DateTime.utc(2026, 11, 26, 15)), isFalse);
      expect(cal.isOpenAt(DateTime.utc(2026, 11, 27, 15)), isTrue);
      expect(cal.isOpenAt(DateTime.utc(2026, 12, 24, 17, 59)), isTrue, reason: '12:59 New York');
      expect(cal.isOpenAt(DateTime.utc(2026, 12, 24, 18)), isFalse, reason: '13:00 New York');
      expect(marketSessionAt(cal, DateTime.utc(2026, 12, 24, 18)).nextOpen, DateTime.utc(2026, 12, 24, 23));
    });

    test('missing / malformed / unknown zone → null (the local rule is used)', () {
      expect(SessionCalendar.tryParse(null), isNull);
      expect(SessionCalendar.tryParse('x'), isNull);
      expect(SessionCalendar.tryParse({..._fxproJson, 'tz': 'Europe/Paris'}), isNull);
      expect(SessionCalendar.tryParse({..._fxproJson}..remove('tz')), isNull);
      expect(SessionCalendar.tryParse({..._fxproJson}..remove('week_close')), isNull, reason: 'both or neither');
      expect(SessionCalendar.tryParse({..._fxproJson, 'week_open': {'day': 'sun', 'time': '25:00'}}), isNull);
      expect(SessionCalendar.tryParse({..._fxproJson, 'daily_breaks': 'x'}), isNull);
      expect(
        SessionCalendar.tryParse({
          ..._fxproJson,
          'holidays': [
            {'start': '2026-12-24T13:00+01:00', 'end': '2026-12-24T18:00'},
          ],
        }),
        isNull,
      );
      // without week points it trades all week (crypto)
      expect(marketSessionAt(SessionCalendar.tryParse({'tz': 'UTC'})!, _saturday), const MarketSession(open: true));
    });

    test('the instrument list carries session_calendar into the resolution', () {
      final rows = [
        InstrumentDto.fromJson(const Json({
          'id': 'srv-gold',
          'symbol': 'XAU/USD',
          'source': 'fxpro',
          'market': 'commodity',
          'price_precision': 2,
          'is_active': true,
          'session_calendar': _fxproJson,
        })),
      ];
      final gold = resolveCatalog(rows).firstWhere((r) => r.symbol == _gold);
      expect(gold.sessionCalendar, _fxpro);
      final none = resolveCatalog([
        InstrumentDto.fromJson(const Json({
          'id': 'srv-gold',
          'symbol': 'XAU/USD',
          'source': 'fxpro',
          'market': 'commodity',
          'is_active': true,
          'session_calendar': null,
        })),
      ]).firstWhere((r) => r.symbol == _gold);
      expect(none.sessionCalendar, isNull);
    });
  });

  // ── MarketStatus (provider) ─────────────────────────────────

  group('MarketStatus', () {
    final wednesday = DateTime.utc(2026, 12, 9, 14, 5);

    test('open + socket down = Delayed', () async {
      final c = await _container(now: wednesday);
      c.read(_lastPrice.notifier).state = wednesday;
      for (final s in [null, RealtimeState.connecting, RealtimeState.reconnecting, RealtimeState.closed]) {
        c.read(_socket.notifier).state = s;
        expect(c.read(marketStatusProvider(_gold)), MarketStatus.delayed, reason: '$s');
      }
    });

    test('open + connected + last update 3 min old = Delayed; 2 min old = Live; fresh = Live', () async {
      final c = await _container(now: wednesday);
      c.read(_socket.notifier).state = RealtimeState.connected;
      c.read(_lastPrice.notifier).state = wednesday.subtract(const Duration(minutes: 3));
      expect(c.read(marketStatusProvider(_gold)), MarketStatus.delayed);
      c.read(_lastPrice.notifier).state = wednesday.subtract(const Duration(minutes: 2));
      expect(c.read(marketStatusProvider(_gold)), MarketStatus.live);
      c.read(_lastPrice.notifier).state = wednesday;
      expect(c.read(marketStatusProvider(_gold)), MarketStatus.live);
    });

    test('open + connected but no price yet = Delayed', () async {
      final c = await _container(now: wednesday);
      c.read(_socket.notifier).state = RealtimeState.connected;
      expect(c.read(marketStatusProvider(_gold)), MarketStatus.delayed);
    });

    test('closed beats a connected socket and a fresh price (the reported bug)', () async {
      final bug = DateTime.utc(2026, 12, 11, 22, 11);
      final c = await _container(now: bug);
      c.read(_socket.notifier).state = RealtimeState.connected;
      c.read(_lastPrice.notifier).state = bug;
      expect(c.read(marketStatusProvider(_gold)), MarketStatus.closed(opensAt: DateTime.utc(2026, 12, 13, 22)));
    });

    test('the server field overrides the local rule; the local rule is used when it is missing', () async {
      final sunday = DateTime.utc(2026, 12, 13, 22, 30); // local rule: open; FxPro winter: opens 23:00
      final server = await _container(calendar: _fxpro, now: sunday);
      expect(server.read(marketStatusProvider(_gold)), MarketStatus.closed(opensAt: DateTime.utc(2026, 12, 13, 23)));
      final local = await _container(now: sunday);
      expect(local.read(marketStatusProvider(_gold)), MarketStatus.delayed, reason: 'open by the local rule');
      // and the other way: Tuesday 22:30 UTC is the server's daily break, the local rule has none
      final tuesday = DateTime.utc(2026, 12, 8, 22, 30);
      expect((await _container(calendar: _fxpro, now: tuesday)).read(marketStatusProvider(_gold))!.isClosed, isTrue);
      expect((await _container(now: tuesday)).read(marketStatusProvider(_gold))!.isClosed, isFalse);
    });

    test('simulated pairs have no MarketStatus (they keep their feed pill)', () async {
      final c = await _container(now: _saturday);
      for (final s in ['EUR/USD', 'GBP/USD', 'USD/JPY']) {
        expect(c.read(marketStatusProvider(s)), isNull, reason: s);
      }
    });

    test('the server calendar is asked again on resume (at most every 5 min; a failure keeps the last one)',
        () async {
      var calls = 0;
      var fail = false;
      var now = wednesday;
      final c = ProviderContainer(overrides: [
        ..._statusOverrides(now: () => now),
        sessionCalendarFetcherProvider.overrideWithValue((id) async {
          calls++;
          expect(id, 'srv-gold');
          if (fail) throw StateError('offline');
          return _fxpro;
        }),
      ]);
      addTearDown(c.dispose);
      await c.read(resolvedInstrumentsProvider.future);
      c.listen(sessionCalendarProvider(_gold), (_, __) {});
      expect(c.read(sessionCalendarProvider(_gold)), isNull);
      final active = c.read(appActiveProvider.notifier) as _Active;
      Future<void> resume() async {
        active.set(false);
        active.set(true);
        await pumpEventQueue();
      }

      await resume();
      expect(calls, 1);
      expect(c.read(sessionCalendarProvider(_gold)), _fxpro);
      await resume();
      expect(calls, 1, reason: 'within 5 min: not asked again');
      now = now.add(const Duration(minutes: 6));
      fail = true;
      await resume();
      expect(calls, 2);
      expect(c.read(sessionCalendarProvider(_gold)), _fxpro, reason: 'the failure keeps the last calendar');
    });
  });

  // ── Timers, resume, UI ──────────────────────────────────────

  group('boundary timer and resume', () {
    testWidgets('Friday 21:54 → the pill flips to "Market closed" exactly at 21:55 (one timer, no polling)',
        (tester) async {
      var now = DateTime.utc(2026, 12, 11, 21, 54);
      await _pumpProbe(tester, now: () => now);
      expect(find.text('Delayed'), findsOneWidget);
      now = DateTime.utc(2026, 12, 11, 21, 54, 59);
      await tester.pump(const Duration(seconds: 59));
      expect(find.text('Delayed'), findsOneWidget, reason: '21:54:59 is still open');
      now = DateTime.utc(2026, 12, 11, 21, 55);
      await tester.pump(const Duration(seconds: 1));
      expect(find.text('Market closed'), findsOneWidget);
      expect(find.text('Opens ${_deviceTime(DateTime.utc(2026, 12, 13, 22))}'), findsOneWidget);
    });

    testWidgets('Sunday 21:59 closed → 22:00 open', (tester) async {
      var now = DateTime.utc(2026, 12, 13, 21, 59);
      await _pumpProbe(tester, now: () => now);
      expect(find.text('Market closed'), findsOneWidget);
      now = DateTime.utc(2026, 12, 13, 22);
      await tester.pump(const Duration(minutes: 1));
      expect(find.text('Market closed'), findsNothing);
      expect(find.text('Delayed'), findsOneWidget);
    });

    testWidgets('Live turns Delayed the moment the last price is older than 2 minutes', (tester) async {
      var now = DateTime.utc(2026, 12, 9, 14, 5);
      final c = await _pumpProbe(tester, now: () => now);
      c.read(_socket.notifier).state = RealtimeState.connected;
      c.read(_lastPrice.notifier).state = now;
      await tester.pump();
      expect(find.text('Live'), findsOneWidget);
      now = now.add(const Duration(minutes: 2));
      await tester.pump(const Duration(minutes: 2));
      expect(find.text('Live'), findsOneWidget, reason: '2 min old is still Live');
      now = now.add(const Duration(seconds: 1));
      await tester.pump(const Duration(seconds: 1));
      expect(find.text('Delayed'), findsOneWidget);
    });

    testWidgets('re-evaluated on resume (the device slept past the boundary)', (tester) async {
      var now = DateTime.utc(2026, 12, 11, 20);
      final c = await _pumpProbe(tester, now: () => now);
      expect(find.text('Delayed'), findsOneWidget);
      now = _saturday;
      final active = c.read(appActiveProvider.notifier) as _Active;
      active.set(false);
      await tester.pump();
      active.set(true);
      await tester.pump();
      expect(find.text('Market closed'), findsOneWidget);
    });

    testWidgets('reduced motion: the flip has no animation', (tester) async {
      tester.platformDispatcher.accessibilityFeaturesTestValue = const FakeAccessibilityFeatures(disableAnimations: true);
      addTearDown(tester.platformDispatcher.clearAccessibilityFeaturesTestValue);
      var now = DateTime.utc(2026, 12, 11, 21, 54);
      await _pumpProbe(tester, now: () => now);
      now = DateTime.utc(2026, 12, 11, 21, 55);
      await tester.pump(const Duration(minutes: 1));
      expect(find.text('Market closed'), findsOneWidget);
      expect(tester.hasRunningAnimations, isFalse);
    });
  });

  group('pill: words, Opens line, semantics', () {
    for (final locale in ['en', 'ar']) {
      testWidgets('closed ($locale): icon + word + "Opens <day> <time>" in the device zone; one spoken label',
          (tester) async {
        final semantics = tester.ensureSemantics();
        await _pumpProbe(tester, now: () => _saturday, locale: locale);
        final when = _deviceTime(_sundayOpen, locale: locale);
        final word = locale == 'ar' ? 'السوق مغلق' : 'Market closed';
        final opens = locale == 'ar' ? 'يفتح $when' : 'Opens $when';
        final spoken = locale == 'ar' ? '$word, يفتح $when' : '$word, opens $when';
        expect(find.text(word), findsOneWidget);
        expect(find.text(opens), findsOneWidget);
        expect(find.byIcon(Icons.lock_clock_outlined), findsOneWidget, reason: 'icon + word, never colour only');
        expect(find.bySemanticsLabel(spoken), findsOneWidget);
        semantics.dispose();
      });
    }

    testWidgets('Delayed (EN + AR): neutral colour (not up / down), clock icon', (tester) async {
      await _pumpProbe(tester, now: () => DateTime.utc(2026, 12, 9, 14, 5));
      expect(find.text('Delayed'), findsOneWidget);
      expect(find.byIcon(Icons.schedule_rounded), findsOneWidget);
      final c = tester.element(find.byType(MarketStatusPill)).colors;
      final icon = tester.widget<Icon>(find.byIcon(Icons.schedule_rounded));
      final word = tester.widget<Text>(find.text('Delayed')).style?.color;
      expect(icon.color, c.fg3);
      expect(word, c.fg2);
      for (final color in [icon.color, word]) {
        expect(color, isNot(anyOf(c.up, c.down)), reason: 'neutral, not the up / down colours');
      }
      await tester.pumpWidget(const SizedBox());
      await _pumpProbe(tester, now: () => DateTime.utc(2026, 12, 9, 14, 5), locale: 'ar');
      expect(find.text('متأخر'), findsOneWidget);
    });
  });

  // ── Screens ─────────────────────────────────────────────────

  group('screens share one MarketStatus', () {
    testWidgets('closed: Signals header and Market screen show the same "Market closed" + Opens; no flash; 24h kept',
        (tester) async {
      await _pumpSignals(tester, _saturday);
      final header = find.byType(AiInstrumentHeaderCard);
      final headerStatus = _pillIn(tester, header);
      expect(headerStatus, MarketStatus.closed(opensAt: _sundayOpen));
      expect(find.descendant(of: header, matching: find.text('Market closed')), findsOneWidget);
      expect(find.descendant(of: header, matching: find.text('Opens ${_deviceTime(_sundayOpen)}')), findsOneWidget);
      expect(find.descendant(of: header, matching: find.text('Live')), findsNothing);
      expect(tester.widget<PriceFlash>(find.descendant(of: header, matching: find.byType(PriceFlash))).flash, isFalse);
      expect(find.descendant(of: header, matching: find.byType(DirectionText)), findsOneWidget, reason: '24h kept');
      // empty current setup: closed + when it opens, not "every 15 minutes"
      expect(find.textContaining('every 15 minutes'), findsNothing);
      expect(find.textContaining('The market is closed.'), findsOneWidget);
      expect(find.textContaining(_deviceTime(_sundayOpen)), findsNWidgets(2), reason: 'pill line + empty text');

      final change = ProviderScope.containerOf(tester.element(header)).read(quoteProvider(_gold))!.changePercent;
      await _openMarketFromHeader(tester);
      final market = find.byType(MarketScreen);
      expect(_pillIn(tester, market), headerStatus);
      expect(find.descendant(of: market, matching: find.text('Market closed')), findsOneWidget);
      expect(find.descendant(of: market, matching: find.text('Opens ${_deviceTime(_sundayOpen)}')), findsOneWidget);
      expect(find.descendant(of: market, matching: find.text('Live')), findsNothing);
      expect(tester.widget<PriceFlash>(find.descendant(of: market, matching: find.byType(PriceFlash))).flash, isFalse);
      final shown = tester.widget<DirectionText>(find.descendant(of: market, matching: find.byType(DirectionText)).first);
      expect(shown.value, change, reason: 'the 24h change stays the last value');
    });

    testWidgets('open without a socket: both say Delayed, prices flash again', (tester) async {
      await _pumpSignals(tester, DateTime.utc(2026, 10, 21, 14, 5));
      final header = find.byType(AiInstrumentHeaderCard);
      expect(_pillIn(tester, header), MarketStatus.delayed);
      expect(tester.widget<PriceFlash>(find.descendant(of: header, matching: find.byType(PriceFlash))).flash, isTrue);
      expect(find.textContaining('every 15 minutes'), findsOneWidget);
      await _openMarketFromHeader(tester);
      expect(_pillIn(tester, find.byType(MarketScreen)), MarketStatus.delayed);
      expect(find.byType(FeedStatusPill), findsNothing, reason: 'no connection pill for real gold when online');
    });

    testWidgets('Home gold row: the same closed status (pill + spoken Opens), no flash', (tester) async {
      final semantics = tester.ensureSemantics();
      usePhoneSize(tester, height: 1800);
      await tester.pumpWidget(await testScope(
        const TestApp(),
        overrides: [
          ...aiSetupsOverrides(FakeAiSetupsServer()),
          marketNowProvider.overrideWithValue(() => _saturday),
        ],
      ));
      await tester.pumpAndSettle();
      final row = find.byWidgetPredicate((w) => w is WatchlistRow && w.instrument.symbol == _gold);
      expect(_pillIn(tester, row), MarketStatus.closed(opensAt: _sundayOpen));
      expect(tester.widget<MarketStatusPill>(find.descendant(of: row, matching: find.byType(MarketStatusPill))).showOpens,
          isFalse);
      expect(tester.widget<PriceFlash>(find.descendant(of: row, matching: find.byType(PriceFlash))).flash, isFalse);
      expect(tester.getSemantics(row).label, contains('Market closed, opens ${_deviceTime(_sundayOpen)}'));
      semantics.dispose();
    });

    testWidgets('simulated pairs unchanged on a closed weekend: feed pill + Simulated tag, no MarketStatus',
        (tester) async {
      usePhoneSize(tester, height: 1800);
      await tester.pumpWidget(await testScope(
        const TestApp(home: MarketScreen(symbol: 'EUR/USD')),
        overrides: [
          ...aiSetupsOverrides(FakeAiSetupsServer()),
          marketNowProvider.overrideWithValue(() => _saturday),
        ],
      ));
      await tester.pumpAndSettle();
      expect(find.byType(MarketStatusPill), findsNothing);
      expect(tester.widget<FeedStatusPill>(find.byType(FeedStatusPill)).status, FeedStatus.live);
      expect(find.text('Simulated'), findsWidgets);
      expect(find.text('Market closed'), findsNothing);
    });

    for (final locale in ['en', 'ar']) {
      for (final theme in ['light', 'dark']) {
        testWidgets('text scale 2.0 ($locale, $theme): closed header + Market screen fit, RTL', (tester) async {
          useLargeText(tester);
          await _pumpSignals(tester, _saturday, locale: locale, theme: theme, height: 3200);
          final header = find.byType(AiInstrumentHeaderCard);
          final word = locale == 'ar' ? 'السوق مغلق' : 'Market closed';
          expect(find.descendant(of: header, matching: find.text(word)), findsOneWidget);
          expect(Directionality.of(tester.element(header)), locale == 'ar' ? TextDirection.rtl : TextDirection.ltr);
          expect(tester.takeException(), isNull);
          await _openMarketFromHeader(tester);
          expect(find.descendant(of: find.byType(MarketScreen), matching: find.text(word)), findsOneWidget);
          expect(tester.takeException(), isNull);
        });
      }
    }
  });
}
