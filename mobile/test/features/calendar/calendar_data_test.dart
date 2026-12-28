import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/database/app_database_holder.dart';
import 'package:trading_app/core/database/cache_support.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/calendar/data/caching_calendar_repository.dart';
import 'package:trading_app/features/calendar/data/calendar_repository.dart';
import 'package:trading_app/features/calendar/models/calendar_failure.dart';
import 'package:trading_app/features/calendar/models/calendar_filter.dart';
import 'package:trading_app/features/calendar/models/calendar_models.dart';
import 'package:trading_app/features/calendar/view_models/calendar_view_models.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_calendar.dart';

// MOBILE-CALENDAR: العقد (الطلب، قراءة الـ JSON، كل رمز خطأ)، الكاش، التجميع
// حسب اليوم المحلي، التصفية

final _query = CalendarQuery(
  start: DateTime.utc(2026, 10, 19),
  end: DateTime.utc(2026, 10, 26),
  currencies: 'USD',
  minImpact: EventImpact.medium,
);

Map<String, Object?> _list(List<Map<String, Object?>> events) => {
      'as_of': '2026-10-21T14:05:00Z',
      'start': '2026-10-19T00:00:00Z',
      'end': '2026-10-26T00:00:00Z',
      'currencies': ['USD'],
      'min_impact': 'medium',
      'events': events,
    };

/// منطقة زمنية ثابتة (الاختبار ما بيعتمد على توقيت الجهاز)
DateTime Function(DateTime) _zone(int hours) => (utc) => utc.add(Duration(hours: hours));

EconomicEvent _event(Map<String, Object?> json) => EconomicEvent.fromJson(Json(json))!;

void main() {
  group('ApiCalendarRepository', () {
    test('sends start, end, currencies and min_impact (never as_of) and parses events', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, _list([
            calendarEventJson(actual: '0.3%', forecast: '0.2%', previous: '0.4%', actualValue: 0.3, forecastValue: 0.2, previousValue: 0.4),
            calendarEventJson(key: 'nfp', title: 'Non-Farm Employment Change', noTime: true, timeLabel: 'Tentative', day: '2026-10-23'),
          ])));
      final week = await ApiCalendarRepository(fakeApiClient(adapter)).events(_query);

      final request = adapter.to('/calendar/events').single;
      expect(request.method, 'GET');
      expect(request.queryParameters, {
        'start': '2026-10-19T00:00:00.000Z',
        'end': '2026-10-26T00:00:00.000Z',
        'currencies': 'USD',
        'min_impact': 'medium',
      });
      expect(request.queryParameters.containsKey('as_of'), isFalse);
      expect(week.events, hasLength(2));
      final cpi = week.events.first;
      expect(cpi.scheduledAt, DateTime.utc(2026, 10, 21, 12, 30));
      expect(cpi.actual, '0.3%');
      expect(cpi.outcome, ReleaseOutcome.above);
      final nfp = week.events.last;
      expect(nfp.scheduledAt, isNull);
      expect(nfp.hasExactTime, isFalse);
      expect(nfp.timeLabel, 'Tentative');
      expect(nfp.scheduledDate, DateTime.utc(2026, 10, 23));
      expect(nfp.actual, isNull);
      expect(nfp.actualValue, isNull);
      expect(nfp.outcome, isNull);
    });

    test('history path encodes the key; versions stay oldest first', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, {
            'event_key': 'a/b c',
            'versions': [
              calendarEventJson(key: 'a/b c', forecast: '0.2%', fetchedAt: DateTime.utc(2026, 10, 1)),
              calendarEventJson(key: 'a/b c', forecast: '0.2%', actual: '0.1%', actualValue: 0.1, forecastValue: 0.2, fetchedAt: DateTime.utc(2026, 10, 21)),
            ],
          }));
      final history = await ApiCalendarRepository(fakeApiClient(adapter)).history('a/b c');
      expect(adapter.requests.single.uri.path, endsWith('/calendar/events/a%2Fb%20c/history'));
      expect(history.versions, hasLength(2));
      expect(history.latest!.actual, '0.1%');
      expect(history.latest!.outcome, ReleaseOutcome.below);
    });

    test('drops broken items quietly; an unreadable body is a server error', () async {
      final ok = FakeApiAdapter((_) => FakeReply(200, _list([
            calendarEventJson(),
            {'event_key': 'x', 'title': 'no date'},
            {...calendarEventJson(key: 'bad-impact'), 'impact': 'extreme'},
          ])));
      expect((await ApiCalendarRepository(fakeApiClient(ok)).events(_query)).events, hasLength(1));

      final broken = FakeApiAdapter((_) => const FakeReply(200, {'nope': true}));
      await expectLater(
        ApiCalendarRepository(fakeApiClient(broken)).events(_query),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server)),
      );
    });

    final cases = <(FakeReply, CalendarFailureKind)>[
      (const FakeReply(401, {'detail': 'Not authenticated'}), CalendarFailureKind.sessionEnded),
      (const FakeReply(403, {'detail': 'Forbidden'}), CalendarFailureKind.forbidden),
      (const FakeReply(404, {'detail': 'Event not found'}), CalendarFailureKind.notFound),
      (const FakeReply(409, {'detail': 'Conflict'}), CalendarFailureKind.conflict),
      (const FakeReply(422, {'detail': 'at most 31 days per request'}), CalendarFailureKind.invalidRange),
      (const FakeReply(429, {'detail': 'Rate limit exceeded'}, {'Retry-After': '30'}), CalendarFailureKind.rateLimited),
      (const FakeReply(503, {'detail': {'code': 'not_configured', 'message': 'off'}}), CalendarFailureKind.unavailable),
      (const FakeReply(500, {'detail': 'boom'}), CalendarFailureKind.generic),
    ];
    for (final (reply, kind) in cases) {
      test('HTTP ${reply.status} → ${kind.name}', () async {
        final adapter = FakeApiAdapter((_) => reply);
        try {
          await ApiCalendarRepository(fakeApiClient(adapter)).events(_query);
          fail('expected an error');
        } catch (e) {
          final failure = calendarFailureFrom(e);
          expect(failure.kind, kind);
          if (reply.status == 429) expect(failure.retryAfter, const Duration(seconds: 30));
          if (reply.status == 503) expect(failure.code, 'not_configured');
        }
      });
    }

    test('no connection → offline; timeout → timeout; no saved data → offline', () async {
      final down = FakeApiAdapter((_) => FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'down')));
      await expectLater(
        ApiCalendarRepository(fakeApiClient(down)).events(_query).catchError((Object e) => throw calendarFailureFrom(e)),
        throwsA(isA<CalendarFailure>().having((f) => f.kind, 'kind', CalendarFailureKind.offline)),
      );
      final slow = FakeApiAdapter((_) => FakeReply.fail((o) => DioException.receiveTimeout(timeout: Duration.zero, requestOptions: o)));
      await expectLater(
        ApiCalendarRepository(fakeApiClient(slow)).events(_query).catchError((Object e) => throw calendarFailureFrom(e)),
        throwsA(isA<CalendarFailure>().having((f) => f.kind, 'kind', CalendarFailureKind.timeout)),
      );
      expect(calendarFailureFrom(const NoSavedDataException()).kind, CalendarFailureKind.offline);
    });
  });

  group('CachingCalendarRepository', () {
    late AppDatabaseHolder db;
    setUp(() => db = AppDatabaseHolder.memory());
    tearDown(() => db.close());

    test('live answer is saved; offline later serves it with its saved time', () async {
      var offline = false;
      final source = FakeCalendarRepository(rows: [calendarEventJson()]);
      final repo = CachingCalendarRepository(
        source: source,
        cache: CalendarCache(db),
        isOffline: () => offline,
        clock: () => DateTime.utc(2026, 10, 21, 14),
      );
      final live = await repo.events(_query);
      expect(live.savedAt, isNull);
      await repo.flushWrites();

      offline = true;
      final saved = await repo.events(_query);
      expect(saved.events.single.title, 'CPI m/m');
      expect(saved.savedAt, DateTime.utc(2026, 10, 21, 14));
      expect(source.queries, hasLength(1));
    });

    test('offline with nothing saved → NoSavedDataException', () async {
      final repo = CachingCalendarRepository(source: FakeCalendarRepository(), cache: CalendarCache(db), isOffline: () => true);
      await expectLater(repo.events(_query), throwsA(isA<NoSavedDataException>()));
    });

    test('503 falls back to the saved copy; 422 / 404 are never hidden', () async {
      final source = FakeCalendarRepository(rows: [calendarEventJson()]);
      final repo = CachingCalendarRepository(source: source, cache: CalendarCache(db), isOffline: () => false);
      await repo.events(_query);
      await repo.flushWrites();

      source.error = const ApiException(ApiErrorKind.server, statusCode: 503);
      expect((await repo.events(_query)).savedAt, isNotNull);

      source.error = const ApiException(ApiErrorKind.validation, statusCode: 422);
      await expectLater(repo.events(_query), throwsA(isA<ApiException>()));

      source.historyError = const ApiException(ApiErrorKind.notFound, statusCode: 404);
      await expectLater(repo.history('evt-1'), throwsA(isA<ApiException>()));
    });

    test('keeps only the newest entries', () async {
      var t = DateTime.utc(2026, 1, 1);
      final cache = CalendarCache(db, maxEntries: 2);
      for (var i = 0; i < 4; i++) {
        t = t.add(const Duration(minutes: 1));
        await cache.save('events:$i', const {'start': 'x'}, t);
      }
      expect(await cache.count(), 2);
      expect(await cache.read('events:0'), isNull);
      expect(await cache.read('events:3'), isNotNull);
    });
  });

  group('grouping by local day', () {
    final late = _event(calendarEventJson(key: 'late', at: DateTime.utc(2026, 10, 21, 23, 30)));
    final early = _event(calendarEventJson(key: 'early', at: DateTime.utc(2026, 10, 21, 1)));
    final allDay = _event(calendarEventJson(key: 'holiday', noTime: true, impact: 'holiday', timeLabel: 'All Day', day: '2026-10-21'));

    test('UTC+3: the 23:30 UTC release moves to the next local day', () {
      final days = groupByDay([early, late, allDay], toLocal: _zone(3));
      expect(days.map((d) => d.day), [DateTime(2026, 10, 21), DateTime(2026, 10, 22)]);
      expect(days.first.events.map((e) => e.eventKey), ['holiday', 'early']);
      expect(days.last.events.single.eventKey, 'late');
    });

    test('UTC−5: the 01:00 UTC release moves to the day before', () {
      final days = groupByDay([early, late, allDay], toLocal: _zone(-5));
      expect(days.map((d) => d.day), [DateTime(2026, 10, 20), DateTime(2026, 10, 21)]);
      expect(days.first.events.single.eventKey, 'early');
      // بلا وقت: يوم نيويورك متل ما هو، وأول اليوم
      expect(days.last.events.map((e) => e.eventKey), ['holiday', 'late']);
    });

    test('same time keeps the server order', () {
      final a = _event(calendarEventJson(key: 'a'));
      final b = _event(calendarEventJson(key: 'b'));
      expect(groupByDay([b, a], toLocal: _zone(0)).single.events.map((e) => e.eventKey), ['b', 'a']);
    });
  });

  group('outcome compares parsed numbers only', () {
    test('above / below / in line / unknown', () {
      expect(_event(calendarEventJson(actualValue: 5, forecastValue: 4)).outcome, ReleaseOutcome.above);
      expect(_event(calendarEventJson(actualValue: 3, forecastValue: 4)).outcome, ReleaseOutcome.below);
      expect(_event(calendarEventJson(actualValue: 0.3, forecastValue: 0.3)).outcome, ReleaseOutcome.inLine);
      // نص بلا رقم محلّل: ما منخمّن
      expect(_event(calendarEventJson(actual: '0.3%', forecast: '0.2%')).outcome, isNull);
      expect(_event(calendarEventJson(actualValue: 1)).outcome, isNull);
    });

    test('isUpcoming: after now, or untimed from today; hasFigures', () {
      final now = DateTime.utc(2026, 10, 21, 14, 5);
      expect(_event(calendarEventJson(at: DateTime.utc(2026, 10, 21, 15))).isUpcoming(now), isTrue);
      expect(_event(calendarEventJson(at: DateTime.utc(2026, 10, 21, 12))).isUpcoming(now), isFalse);
      expect(_event(calendarEventJson(noTime: true, day: '2026-10-21')).isUpcoming(now, _zone(0)), isTrue);
      expect(_event(calendarEventJson(noTime: true, day: '2026-10-20')).isUpcoming(now, _zone(0)), isFalse);
      expect(_event(calendarEventJson()).hasFigures, isFalse);
      expect(_event(calendarEventJson(previous: '1%')).hasFigures, isTrue);
    });

    test('toJson round-trips through fromJson', () {
      final e = _event(calendarEventJson(noTime: true, timeLabel: 'All Day', actual: '1.2K', actualValue: 1200));
      final back = EconomicEvent.fromJson(Json(e.toJson()))!;
      expect(back.toJson(), e.toJson());
    });
  });

  group('CalendarFilter', () {
    // أربعاء 21 تشرين الأول 2026
    final now = DateTime(2026, 10, 21, 15);

    test('defaults: this week from Monday, high + medium, USD', () {
      const f = CalendarFilter();
      expect(f.isDefault, isTrue);
      final w = f.window(now);
      expect(w.start, DateTime(2026, 10, 19));
      expect(w.end, DateTime(2026, 10, 26));
      final q = f.query(now);
      expect(q.currencies, 'USD');
      expect(q.minImpact, EventImpact.medium);
    });

    test('next week, all currencies, holidays included', () {
      final f = const CalendarFilter().copyWith(
        range: CalendarRange.nextWeek,
        allCurrencies: true,
        impacts: {EventImpact.high, EventImpact.holiday},
      );
      expect(f.window(now).start, DateTime(2026, 10, 26));
      expect(f.window(now).end, DateTime(2026, 11, 2));
      expect(f.query(now).currencies, 'ALL');
      expect(f.query(now).minImpact, EventImpact.holiday);
      expect(f.isDefault, isFalse);
    });

    test('custom range: inclusive end, at most 31 days', () {
      expect(CalendarFilter.validCustom(DateTime(2026, 10, 1), DateTime(2026, 10, 31)), isTrue);
      expect(CalendarFilter.validCustom(DateTime(2026, 10, 1), DateTime(2026, 11, 1)), isFalse);
      expect(CalendarFilter.validCustom(DateTime(2026, 10, 5), DateTime(2026, 10, 4)), isFalse);
      final f = const CalendarFilter()
          .copyWith(range: CalendarRange.custom, customStart: DateTime(2026, 10, 1), customEnd: DateTime(2026, 10, 3));
      expect(f.window(now).end, DateTime(2026, 10, 4));
    });

    test('only the chosen impact levels are kept (server sends a minimum)', () {
      final week = CalendarWeek(
        start: DateTime.utc(2026),
        end: DateTime.utc(2026, 1, 8),
        events: [
          _event(calendarEventJson(key: 'h', impact: 'high')),
          _event(calendarEventJson(key: 'm', impact: 'medium')),
          _event(calendarEventJson(key: 'l', impact: 'low')),
        ],
      );
      expect(week.onlyImpacts({EventImpact.high, EventImpact.low}).events.map((e) => e.eventKey), ['h', 'l']);
    });
  });

  group('next event for the Home card', () {
    final now = DateTime.utc(2026, 10, 21, 14, 5);

    test('first high-impact release after now; untimed counts from today', () {
      final events = [
        _event(calendarEventJson(key: 'past', at: DateTime.utc(2026, 10, 21, 12, 30))),
        _event(calendarEventJson(key: 'medium', impact: 'medium', at: DateTime.utc(2026, 10, 21, 18))),
        _event(calendarEventJson(key: 'next', at: DateTime.utc(2026, 10, 22, 12, 30))),
        _event(calendarEventJson(key: 'later', at: DateTime.utc(2026, 10, 23, 12, 30))),
      ];
      expect(nextEvent(events, now, toLocal: _zone(0))!.eventKey, 'next');
      expect(nextEvent([events.first], now, toLocal: _zone(0)), isNull);

      final untimed = _event(calendarEventJson(key: 'tentative', noTime: true, timeLabel: 'Tentative', day: '2026-10-21'));
      expect(nextEvent([untimed, events[2]], now, toLocal: _zone(0))!.eventKey, 'tentative');
    });
  });
}
