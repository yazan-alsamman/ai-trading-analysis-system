import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/pre_release/data/pre_release_repository.dart';
import 'package:trading_app/features/pre_release/models/pre_release_models.dart';
import 'package:trading_app/features/pre_release/view_models/pre_release_view_model.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_pre_release.dart';

// MOBILE-PRE-RELEASE: العقد (الطلب، كل حالة، الأرقام المخفية، كل رمز خطأ)،
// أقرب خبر، المطابقة مع التقويم، والمؤقّت

PreReleaseRanges _parse(Map<String, Object?> json) => PreReleaseRanges.fromJson(Json(json))!;

void main() {
  final now = DateTime.utc(2026, 10, 21, 14, 5);

  group('ApiPreReleaseRepository', () {
    test('GET without parameters; parses clusters, nearest first', () async {
      final later = DateTime.utc(2026, 10, 22, 12, 30);
      final adapter = FakeApiAdapter((_) => FakeReply(200, preReleaseJson(clusters: [
            preReleaseClusterJson(at: later, status: 'ok', events: ['Unemployment Claims'], lead: 'Initial Jobless Claims'),
            preReleaseClusterJson(),
            {'status': 'ok', 'events': <Object?>['no time']},
            preReleaseClusterJson(events: const []),
          ])));
      final ranges = await ApiPreReleaseRepository(fakeApiClient(adapter)).ranges();

      final request = adapter.to('/ai/news/pre-release').single;
      expect(request.method, 'GET');
      expect(request.queryParameters, isEmpty);
      expect(ranges.status, PreReleaseStatus.ok);
      expect(ranges.label, kPreReleaseServerLabel);
      expect(ranges.clusters, hasLength(2), reason: 'broken clusters are dropped');
      final first = ranges.clusters.first;
      expect(first.scheduledAt, DateTime.utc(2026, 10, 21, 16, 30));
      expect(first.events, ['Core CPI m/m', 'CPI m/m']);
      expect(first.lead, 'Core CPI m/m');
      expect(first.isProvisional, isTrue);
      expect((first.range!.p20, first.range!.p50, first.range!.p80), (8.42, 13.1, 21.4));
      expect(ranges.clusters.last.scheduledAt, later);
      expect(ranges.clusters.last.title, 'Initial Jobless Claims');
    });

    test('an unreadable body is a server error', () async {
      final adapter = FakeApiAdapter((_) => const FakeReply(200, {'status': 'ok'}));
      await expectLater(
        ApiPreReleaseRepository(fakeApiClient(adapter)).ranges(),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server)),
      );
    });

    for (final (reply, kind) in <(FakeReply, ApiErrorKind)>[
      (const FakeReply(401, {'detail': 'Not authenticated'}), ApiErrorKind.unauthorized),
      (const FakeReply(403, {'detail': 'Forbidden'}), ApiErrorKind.forbidden),
      (const FakeReply(404, {'detail': 'Instrument not found'}), ApiErrorKind.notFound),
      (const FakeReply(409, {'detail': 'Conflict'}), ApiErrorKind.conflict),
      (const FakeReply(422, {'detail': {'code': 'bad_input', 'message': 'no'}}), ApiErrorKind.validation),
      (const FakeReply(429, {'detail': 'Rate limit exceeded'}, {'Retry-After': '30'}), ApiErrorKind.rateLimited),
      (const FakeReply(500, {'detail': 'boom'}), ApiErrorKind.server),
      (const FakeReply(503, {'detail': 'ai-service unavailable'}), ApiErrorKind.server),
    ]) {
      test('HTTP ${reply.status} → ${kind.name}', () async {
        await expectLater(
          ApiPreReleaseRepository(fakeApiClient(FakeApiAdapter((_) => reply))).ranges(),
          throwsA(isA<ApiException>()
              .having((e) => e.kind, 'kind', kind)
              .having((e) => e.retryAfter, 'retryAfter', reply.status == 429 ? const Duration(seconds: 30) : null)),
        );
      });
    }

    test('no connection → network error', () async {
      final down = FakeApiAdapter((_) => FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'down')));
      await expectLater(
        ApiPreReleaseRepository(fakeApiClient(down)).ranges(),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.network)),
      );
    });
  });

  group('statuses', () {
    for (final (status, expected) in [
      ('disabled', PreReleaseStatus.disabled),
      ('not_ready', PreReleaseStatus.notReady),
      ('something_new', PreReleaseStatus.unknown),
    ]) {
      test('$status: nothing active, even if clusters came with it', () {
        final ranges = _parse(preReleaseJson(status: status));
        expect(ranges.status, expected);
        expect(ranges.active(now), isEmpty);
        expect(ranges.near(now), isNull);
      });
    }

    for (final (status, shown) in [
      ('ok', true),
      ('provisional', true),
      ('hidden_coverage', false),
      ('no_lead', false),
      ('no_bars', false),
      ('something_new', false),
    ]) {
      test('cluster $status: numbers ${shown ? 'kept' : 'dropped while parsing'}', () {
        final ranges = _parse(preReleaseJson(clusters: [preReleaseClusterJson(status: status)]));
        expect(ranges.clusters.single.range, shown ? isNotNull : isNull);
        expect(ranges.near(now), shown ? isNotNull : isNull);
      });
    }

    test('missing or unordered numbers are never shown', () {
      for (final json in [
        preReleaseClusterJson(q20: null),
        preReleaseClusterJson(q50: null),
        preReleaseClusterJson(q80: null),
        preReleaseClusterJson(q20: 30),
        preReleaseClusterJson(q20: -1),
        preReleaseClusterJson(q20: 0, q50: 0, q80: 0),
      ]) {
        expect(_parse(preReleaseJson(clusters: [json])).clusters.single.range, isNull);
      }
    });
  });

  group('timing', () {
    final at = DateTime.utc(2026, 10, 21, 16, 30);
    final ranges = _parse(preReleaseJson());

    test('near: from 6 hours before until a minute after', () {
      expect(ranges.near(at.subtract(const Duration(hours: 6, seconds: 1))), isNull);
      expect(ranges.near(at.subtract(const Duration(hours: 6))), isNotNull);
      expect(ranges.near(at.add(const Duration(seconds: 59))), isNotNull);
      expect(ranges.near(at.add(const Duration(minutes: 1))), isNull);
    });

    test('a hidden cluster does not block the next one', () {
      final next = at.add(const Duration(hours: 1));
      final both = _parse(preReleaseJson(clusters: [
        preReleaseClusterJson(status: 'hidden_coverage'),
        preReleaseClusterJson(at: next),
      ]));
      expect(both.near(now)!.scheduledAt, next);
    });

    test('next check: 5 minutes, or sooner when the release ends', () {
      expect(nextPreReleaseCheck(ranges, now), const Duration(minutes: 5));
      expect(nextPreReleaseCheck(ranges, at.subtract(const Duration(minutes: 1))), const Duration(minutes: 2));
      expect(nextPreReleaseCheck(ranges, at.add(const Duration(minutes: 1))), const Duration(minutes: 5));
      expect(nextPreReleaseCheck(ranges, at.add(const Duration(milliseconds: 59900))), const Duration(seconds: 1));
      expect(nextPreReleaseCheck(ranges, now, left: const Duration(minutes: 2)), const Duration(minutes: 2));
    });

    test('calendar match: same minute and exact title', () {
      PreReleaseCluster? match(DateTime? t, String title) => ranges.matching(scheduledAt: t, title: title, now: now);
      expect(match(at, 'CPI m/m'), isNotNull);
      expect(match(at.add(const Duration(seconds: 20)), 'Core CPI m/m'), isNotNull);
      expect(match(at, 'Retail Sales m/m'), isNull);
      expect(match(at.add(const Duration(minutes: 1)), 'CPI m/m'), isNull);
      expect(match(null, 'CPI m/m'), isNull);
    });

    test('memory: fresh for 5 minutes, shown for 10, cleared by an error', () {
      final memory = PreReleaseMemory()..save(ranges, now);
      DateTime after(int minutes) => now.add(Duration(minutes: minutes));
      expect(memory.freshFor(after(2)), const Duration(minutes: 3));
      expect(memory.freshFor(after(5)), isNull);
      expect(memory.recent(after(10)), same(ranges));
      expect(memory.recent(after(11)), isNull);
      memory.expire();
      expect(memory.freshFor(after(1)), isNull);
      expect(memory.recent(after(1)), same(ranges));
      memory.clear();
      expect(memory.recent(after(1)), isNull);
    });
  });
}
