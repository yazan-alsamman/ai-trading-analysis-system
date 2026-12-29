import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:trading_app/core/database/cache_support.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/volatility/data/volatility_repository.dart';
import 'package:trading_app/features/volatility/models/volatility_failure.dart';
import 'package:trading_app/features/volatility/models/volatility_models.dart';
import 'package:trading_app/features/volatility/view_models/volatility_view_models.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_volatility.dart';

// MOBILE-VOLATILITY: العقد (الطلب، قراءة الـ JSON، كل سبب pending، الحقول
// الاختيارية، كل رمز خطأ)، يوم التداول بنيويورك، كاش اليوم

void main() {
  group('ApiVolatilityRepository', () {
    test('today: sends instrument_id and parses an ok day', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, volatilityDayJson(
            costRegime: {
              'status': 'ok',
              'state': 'low_cost',
              'state_label': {'ar': 'تكلفة منخفضة', 'en': 'Low cost'},
            },
            news: [
              {'ts': '2026-10-21T18:00:00Z', 'title': 'FOMC', 'top3': true},
              {'ts': '2026-10-21T12:30:00Z', 'title': 'CPI m/m', 'top3': false},
              {'ts': 'bad', 'title': 'dropped'},
            ],
          )));
      final today = await ApiVolatilityRepository(fakeApiClient(adapter)).today('gold-id');

      final request = adapter.to('/ai/volatility/today').single;
      expect(request.method, 'GET');
      expect(request.queryParameters, {'instrument_id': 'gold-id'});
      expect(today, isA<VolatilityReady>());
      final day = (today as VolatilityReady).value;
      expect(day.day, DateTime.utc(2026, 10, 21));
      expect(day.medianUsd, 36.71);
      expect(day.rangeUsd!.hasBand, isTrue);
      expect(day.rangePct!.p80, 1.4);
      expect(day.expectedMovePct, 1.1);
      expect(day.level, 'normal');
      expect(day.levelLabel!.of('ar'), 'عادي');
      expect(day.levelLabel!.of('en'), 'Normal');
      expect(day.costRegime!.stateLabel!.of('ar'), 'تكلفة منخفضة');
      // الأخبار بالترتيب الزمني، الخبر المكسور بينشال
      expect([for (final n in day.news) n.title], ['CPI m/m', 'FOMC']);
      expect(day.news.last.top3, isTrue);
      expect(day.createdAt, DateTime.utc(2026, 10, 21, 6, 5));
    });

    for (final (reason, expected) in [
      ('before_window', PendingReason.beforeWindow),
      ('weekend', PendingReason.weekend),
      ('not_received', PendingReason.notReceived),
      ('something_new', PendingReason.notReceived),
    ]) {
      test('pending $reason → ${expected.name}', () async {
        final adapter = FakeApiAdapter((_) => FakeReply(200, volatilityPendingJson(reason)));
        final today = await ApiVolatilityRepository(fakeApiClient(adapter)).today('gold-id');
        expect(today, isA<VolatilityPending>().having((p) => p.reason, 'reason', expected));
        expect(today.day, DateTime.utc(2026, 10, 21));
      });
    }

    test('missing optional blocks: no range_usd, cost_regime, level_label, news', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, volatilityDayJson(
            rangeUsd: null,
            levelLabel: null,
            news: const [],
            createdAt: null,
            rangePct: const {'p20': null, 'p50': null, 'p80': null},
          )..remove('cost_regime')));
      final day = ((await ApiVolatilityRepository(fakeApiClient(adapter)).today('gold-id')) as VolatilityReady).value;
      expect(day.rangeUsd, isNull);
      expect(day.rangePct, isNull, reason: 'all-null quantiles = no block');
      expect(day.medianUsd, isNull);
      expect(day.medianPct, 1.1, reason: 'falls back to expected_move_pct');
      expect(day.levelLabel, isNull);
      expect(day.costRegime, isNull);
      expect(day.news, isEmpty);
      expect(day.createdAt, isNull);
    });

    test('history: instrument_id, limit, offset; paging fields', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, {
            'items': volatilityDays(30),
            'total': 45,
            'limit': 30,
            'offset': 0,
          }));
      final page = await ApiVolatilityRepository(fakeApiClient(adapter)).history('gold-id');
      expect(adapter.to('/ai/volatility').single.queryParameters, {'instrument_id': 'gold-id', 'limit': 30, 'offset': 0});
      expect(page.items, hasLength(30));
      expect(page.items.first.day, DateTime.utc(2026, 10, 20), reason: 'newest first');
      expect(page.hasMore, isTrue);
      expect(page.nextOffset, 30);
    });

    test('an unreadable body is a server error', () async {
      final adapter = FakeApiAdapter((_) => const FakeReply(200, {'status': 'ok'}));
      await expectLater(
        ApiVolatilityRepository(fakeApiClient(adapter)).today('gold-id'),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server)),
      );
    });

    final cases = <(FakeReply, VolatilityFailureKind)>[
      (const FakeReply(401, {'detail': 'Not authenticated'}), VolatilityFailureKind.sessionEnded),
      (const FakeReply(403, {'detail': 'Forbidden'}), VolatilityFailureKind.forbidden),
      (const FakeReply(404, {'detail': 'Instrument not found'}), VolatilityFailureKind.notFound),
      (const FakeReply(409, {'detail': 'Conflict'}), VolatilityFailureKind.conflict),
      (const FakeReply(422, {'detail': {'code': 'bad_input', 'message': 'no'}}), VolatilityFailureKind.invalid),
      (const FakeReply(429, {'detail': 'Rate limit exceeded'}, {'Retry-After': '30'}), VolatilityFailureKind.rateLimited),
      (const FakeReply(503, {'detail': {'code': 'not_configured', 'message': 'off'}}), VolatilityFailureKind.unavailable),
      (const FakeReply(500, {'detail': 'boom'}), VolatilityFailureKind.generic),
    ];
    for (final (reply, kind) in cases) {
      test('HTTP ${reply.status} → ${kind.name} (today and history)', () async {
        for (final call in <Future<Object?> Function(VolatilityRepository)>[
          (r) => r.today('gold-id'),
          (r) => r.history('gold-id'),
        ]) {
          try {
            await call(ApiVolatilityRepository(fakeApiClient(FakeApiAdapter((_) => reply))));
            fail('expected an error');
          } catch (e) {
            final failure = volatilityFailureFrom(e);
            expect(failure.kind, kind);
            if (reply.status == 429) expect(failure.retryAfter, const Duration(seconds: 30));
            if (reply.status == 503) expect(failure.code, 'not_configured');
            if (reply.status == 422) expect(failure.code, 'bad_input');
          }
        }
      });
    }

    test('no connection → offline; timeout → timeout; no saved data → offline', () async {
      final down = FakeApiAdapter((_) => FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'down')));
      await expectLater(
        ApiVolatilityRepository(fakeApiClient(down)).today('g').catchError((Object e) => throw volatilityFailureFrom(e)),
        throwsA(isA<VolatilityFailure>().having((f) => f.kind, 'kind', VolatilityFailureKind.offline)),
      );
      final slow = FakeApiAdapter((_) => FakeReply.fail((o) => DioException.receiveTimeout(timeout: Duration.zero, requestOptions: o)));
      await expectLater(
        ApiVolatilityRepository(fakeApiClient(slow)).today('g').catchError((Object e) => throw volatilityFailureFrom(e)),
        throwsA(isA<VolatilityFailure>().having((f) => f.kind, 'kind', VolatilityFailureKind.timeout)),
      );
      expect(volatilityFailureFrom(const NoSavedDataException()).kind, VolatilityFailureKind.offline);
    });
  });

  group('New York trading day', () {
    test('17:00 New York starts the next day (winter and summer)', () {
      // شتاء (EST = UTC−5): 16:59 نيويورك = 21:59 UTC
      expect(newYorkTradingDay(DateTime.utc(2026, 12, 28, 21, 59)), DateTime.utc(2026, 12, 28));
      expect(newYorkTradingDay(DateTime.utc(2026, 12, 28, 22)), DateTime.utc(2026, 12, 29));
      // صيف (EDT = UTC−4)
      expect(newYorkTradingDay(DateTime.utc(2026, 7, 14, 20, 59)), DateTime.utc(2026, 7, 14));
      expect(newYorkTradingDay(DateTime.utc(2026, 7, 14, 21)), DateTime.utc(2026, 7, 15));
    });

    test('the window opens at 02:00 New York and closes at 16:45', () {
      expect(volatilityWindowOpens(DateTime.utc(2026, 12, 28)), DateTime.utc(2026, 12, 28, 7));
      expect(volatilityWindowOpens(DateTime.utc(2026, 7, 14)), DateTime.utc(2026, 7, 14, 6));
      expect(volatilityWindowCloses(DateTime.utc(2026, 12, 28)), DateTime.utc(2026, 12, 28, 21, 45));
    });

    test('pending: before_window waits for 02:00 of that day; weekend for Monday; not_received has no time', () {
      expect(
        VolatilityPending(day: _tue, reason: PendingReason.beforeWindow).expectedAt,
        DateTime.utc(2026, 12, 29, 7),
      );
      // السبت والأحد → الاتنين 02:00 نيويورك
      for (final day in [DateTime.utc(2026, 12, 26), DateTime.utc(2026, 12, 27)]) {
        expect(VolatilityPending(day: day, reason: PendingReason.weekend).expectedAt, DateTime.utc(2026, 12, 28, 7));
      }
      expect(VolatilityPending(day: _tue, reason: PendingReason.notReceived).expectedAt, isNull);
    });

    test('next check: end of the trading day / window open / 5 minutes; at least a minute', () {
      final now = DateTime.utc(2026, 12, 29, 10);
      final ready = VolatilityReady(VolatilityDay(instrumentId: 'g', day: _tue, status: 'ok'));
      expect(nextVolatilityCheck(ready, now), const Duration(hours: 12)); // 17:00 NY = 22:00 UTC
      expect(
        nextVolatilityCheck(VolatilityPending(day: _tue, reason: PendingReason.notReceived), now),
        kVolatilityRecheck,
      );
      expect(
        nextVolatilityCheck(VolatilityPending(day: _tue, reason: PendingReason.beforeWindow), DateTime.utc(2026, 12, 29, 6)),
        const Duration(hours: 1),
      );
      expect(
        nextVolatilityCheck(VolatilityPending(day: _tue, reason: PendingReason.beforeWindow), DateTime.utc(2026, 12, 29, 8)),
        const Duration(minutes: 1),
      );
    });
  });

  group('CachingVolatilityRepository (fixed for the day)', () {
    late SharedPreferences prefs;
    late FakeVolatilityRepository server;
    late DateTime now;
    var offline = false;

    CachingVolatilityRepository repo() =>
        CachingVolatilityRepository(source: server, prefs: prefs, isOffline: () => offline, clock: () => now);

    setUp(() async {
      SharedPreferences.setMockInitialValues({});
      prefs = await SharedPreferences.getInstance();
      server = FakeVolatilityRepository(today: volatilityDayJson(day: '2026-12-29'));
      now = DateTime.utc(2026, 12, 29, 10); // الثلاثاء 05:00 نيويورك
      offline = false;
    });

    test('same New York day: one request, even after an app restart', () async {
      final first = repo();
      expect(await first.today('gold-id'), isA<VolatilityReady>());
      expect(await first.today('gold-id'), isA<VolatilityReady>());
      expect(server.todayCalls, 1);
      await Future<void>.delayed(Duration.zero);
      // تطبيق جديد (ذاكرة فاضية): من الهاتف
      final restarted = repo();
      final again = await restarted.today('gold-id') as VolatilityReady;
      expect(again.value.medianUsd, 36.71);
      expect(again.savedAt, isNull, reason: 'online: shown as live, no "Last updated"');
      expect(server.todayCalls, 1);
    });

    test('the New York day changes at 17:00 → asks again', () async {
      final r = repo();
      await r.today('gold-id');
      now = DateTime.utc(2026, 12, 29, 22); // 17:00 نيويورك = يوم الأربعاء
      server.todayJson = volatilityPendingJson('before_window', day: '2026-12-30');
      expect(await r.today('gold-id'), isA<VolatilityPending>());
      expect(server.todayCalls, 2);
    });

    test('pending is never cached', () async {
      server.todayJson = volatilityPendingJson('not_received', day: '2026-12-29');
      final r = repo();
      await r.today('gold-id');
      await r.today('gold-id');
      expect(server.todayCalls, 2);
    });

    test('offline: today\'s saved copy with its time; nothing saved → NoSavedDataException', () async {
      offline = true;
      await expectLater(repo().today('gold-id'), throwsA(isA<NoSavedDataException>()));
      offline = false;
      await repo().today('gold-id');
      await Future<void>.delayed(Duration.zero);
      offline = true;
      final saved = await repo().today('gold-id') as VolatilityReady;
      expect(saved.savedAt, now);
    });

    test('a saved copy from yesterday is never shown', () async {
      await repo().today('gold-id');
      await Future<void>.delayed(Duration.zero);
      now = DateTime.utc(2026, 12, 30, 10);
      offline = true;
      await expectLater(repo().today('gold-id'), throwsA(isA<NoSavedDataException>()));
    });

    test('pull to refresh asks the server; 503 falls back to today\'s copy; 404 is never hidden', () async {
      final r = repo();
      await r.today('gold-id');
      await r.refreshToday('gold-id');
      expect(server.todayCalls, 2);
      server.error = const ApiException(ApiErrorKind.server, statusCode: 503);
      expect(await r.refreshToday('gold-id'), isA<VolatilityReady>());
      server.error = const ApiException(ApiErrorKind.notFound, statusCode: 404);
      await expectLater(r.refreshToday('gold-id'), throwsA(isA<ApiException>()));
    });
  });
}

/// الثلاثاء 29 كانون الأول 2026
final _tue = DateTime.utc(2026, 12, 29);
