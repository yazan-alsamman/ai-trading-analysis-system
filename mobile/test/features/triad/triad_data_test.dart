import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/triad/data/triad_repository.dart';
import 'package:trading_app/features/triad/models/triad_failure.dart';
import 'package:trading_app/features/triad/models/triad_models.dart';
import 'package:trading_app/features/triad/view_models/triad_view_models.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_triad.dart';
import '../../helpers/test_app.dart' show connectivityOverride;

// MOBILE-TRIAD: العقد (الطلبات، قراءة الـ JSON، الملخص، الحالة، كل رمز خطأ) والصفحات

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  group('ApiTriadRepository', () {
    test('status: live, open count and services', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, triadStatusJson()));
      final status = await ApiTriadRepository(fakeApiClient(adapter)).status();
      expect(adapter.to('/triad/status').single.method, 'GET');
      expect(status.enabled, isTrue);
      expect(status.services, hasLength(2));
      expect(status.openSetups, 2);
      expect(status.health, TriadHealth.live);
      expect(status.staleSince, isNull);
    });

    test('status: stale since the oldest stale heartbeat', () {
      final status = TriadStatus.fromJson(triadStatusJson(stale: true))!;
      expect(status.health, TriadHealth.stale);
      expect(status.staleSince, DateTime.utc(2026, 10, 21, 13, 55));
    });

    test('status: off and waiting', () {
      expect(TriadStatus.fromJson(triadStatusJson(enabled: false, noServices: true))!.health, TriadHealth.off);
      expect(TriadStatus.fromJson(triadStatusJson(noServices: true))!.health, TriadHealth.waiting);
      expect(TriadStatus.fromJson({'services': []}), isNull);
    });

    test('open: sends paging and parses a signal (stop from ref ∓ sl_dist, no target)', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, {
            'items': [
              triadSetupJson(),
              triadSetupJson(id: 'triad-swarm-1', brain: 'SWARM', side: 'sell', state: 'open', tp: 2640.0),
              {'setup_id': 'broken'},
            ],
            'total': 2,
            'limit': 30,
            'offset': 0,
          }));
      final page = await ApiTriadRepository(fakeApiClient(adapter)).openSetups();
      expect(adapter.to('/triad/setups/open').single.queryParameters, {'limit': 30, 'offset': 0});
      expect(page.items, hasLength(2), reason: 'the broken item is dropped');

      final signal = page.items.first;
      expect(signal.brain, 'TREND');
      expect(signal.state, TriadState.signalled);
      expect(signal.side, TriadSide.buy);
      expect(signal.hasFill, isFalse);
      expect(signal.entry, 2650.5);
      expect(signal.stop, closeTo(2644.3, 1e-9));
      expect(signal.target, isNull);
      expect(signal.exitUtc, DateTime.utc(2026, 10, 21, 16, 20));

      final open = page.items.last;
      expect(open.state, TriadState.open);
      expect(open.side, TriadSide.sell);
      expect(open.hasFill, isTrue);
      expect(open.entry, closeTo(2650.7, 1e-9));
      expect(open.stop, 2656.9, reason: 'the trade stop wins over ref + sl_dist');
      expect(open.target, 2640.0);
      expect(open.lots, 0.1);
    });

    test('a sell signal without a trade: stop above the signal price', () {
      final s = TriadSetup.fromJson(Json(triadSetupJson(side: 'sell')))!;
      expect(s.stop, closeTo(2656.7, 1e-9));
    });

    test('closed: sends source, parses R, result source, paper and summary', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, {
            'advisory': 'x',
            'items': [triadSetupJson(state: 'closed', withPaper: true), triadSetupJson(id: 'p1', state: 'closed', source: 'paper', r: null)],
            'total': 2,
            'limit': 30,
            'offset': 0,
            'summary': triadSummaryJson(),
          }));
      final page = await ApiTriadRepository(fakeApiClient(adapter)).closedSetups(source: 'paper', offset: 30);
      expect(adapter.to('/triad/setups/closed').single.queryParameters, {'source': 'paper', 'limit': 30, 'offset': 30});
      final demo = page.items.first;
      expect(demo.r, 1.3);
      expect(demo.resultSource, TriadResultSource.demoAccount);
      expect(demo.result!.exitReason, TriadExitReason.time);
      expect(demo.result!.profitUsd, 83.0);
      expect(demo.paper!.r, 1.2);
      expect(page.items.last.r, isNull, reason: 'R null = stop unknown');
      expect(page.items.last.resultSource, TriadResultSource.paper);
      expect(page.summary.trades, 3);
      expect(page.summary.wins, 2);
      expect(page.summary.losses, 1);
      expect(page.summary.totalR, 1.6);
      expect(page.summary.meanR, 0.53);
      expect(page.summary.profitUsd, 101.5);
    });

    test('closed: a missing summary is an empty one', () {
      final page = TriadClosedPage.fromJson({'items': [], 'total': 0})!;
      expect(page.summary.trades, 0);
      expect(page.summary.meanR, isNull);
    });

    test('setup: id is encoded in the path', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, triadSetupJson(id: 'triad-levels:v12.1')));
      final s = await ApiTriadRepository(fakeApiClient(adapter)).setup('triad-levels:v12.1');
      expect(adapter.requests.single.uri.path, endsWith('/triad/setups/triad-levels%3Av12.1'));
      expect(s.id, 'triad-levels:v12.1');
    });

    test('unknown state and exit reason are kept, not guessed', () {
      final json = triadSetupJson(state: 'closed', exitReason: 'new_reason')..['state'] = 'archived';
      final s = TriadSetup.fromJson(Json(json))!;
      expect(s.state, TriadState.unknown);
      expect(s.rawState, 'archived');
      expect(s.result!.exitReason, TriadExitReason.unknown);
    });

    test('an unreadable body is a server error', () async {
      final adapter = FakeApiAdapter((_) => const FakeReply(200, {'nope': true}));
      await expectLater(
        ApiTriadRepository(fakeApiClient(adapter)).status(),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server)),
      );
    });

    for (final (status, body, headers, expected) in [
      (401, {'detail': 'Not authenticated'}, const <String, String>{}, TriadFailureKind.sessionEnded),
      (403, {'detail': 'TRIAD signals are for admins only'}, const <String, String>{}, TriadFailureKind.forbidden),
      (404, {'detail': 'Setup not found'}, const <String, String>{}, TriadFailureKind.notFound),
      (409, {'detail': 'conflict'}, const <String, String>{}, TriadFailureKind.conflict),
      (422, {'detail': {'code': 'bad_source', 'message': 'x'}}, const <String, String>{}, TriadFailureKind.invalid),
      (429, {'detail': 'Rate limit exceeded'}, const {'Retry-After': '12'}, TriadFailureKind.rateLimited),
      (503, {'detail': 'off'}, const <String, String>{}, TriadFailureKind.unavailable),
      (500, {'detail': 'boom'}, const <String, String>{}, TriadFailureKind.generic),
    ]) {
      test('$status → ${expected.name}', () async {
        final adapter = FakeApiAdapter((_) => FakeReply(status, body, headers));
        try {
          await ApiTriadRepository(fakeApiClient(adapter)).openSetups();
          fail('should throw');
        } catch (error) {
          final failure = triadFailureFrom(error);
          expect(failure.kind, expected);
          if (status == 422) expect(failure.code, 'bad_source');
          if (status == 429) expect(failure.retryAfter, const Duration(seconds: 12));
          expect(failure.hidesSection, status == 401 || status == 403 || status == 404);
        }
      });
    }

    test('no connection → offline', () async {
      final adapter = FakeApiAdapter((_) => FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'x')));
      try {
        await ApiTriadRepository(fakeApiClient(adapter)).status();
        fail('should throw');
      } catch (error) {
        expect(triadFailureFrom(error).kind, TriadFailureKind.offline);
      }
    });
  });

  group('TriadListViewModel', () {
    ProviderContainer container(FakeTriadRepository repo) {
      final c = ProviderContainer(overrides: [triadRepositoryProvider.overrideWithValue(repo), connectivityOverride()]);
      addTearDown(c.dispose);
      return c;
    }

    test('open: first page, then the next without duplicates', () async {
      final repo = FakeTriadRepository(open: [for (var i = 0; i < 45; i++) triadSetupJson(id: 's$i')]);
      final c = container(repo);
      final sub = c.listen(triadListProvider(TriadList.open), (_, __) {});
      addTearDown(sub.close);
      final first = await c.read(triadListProvider(TriadList.open).future);
      expect(first.items, hasLength(30));
      expect(first.hasMore, isTrue);
      await c.read(triadListProvider(TriadList.open).notifier).loadMore();
      final all = c.read(triadListProvider(TriadList.open)).value!;
      expect(all.items, hasLength(45));
      expect(all.hasMore, isFalse);
      expect(repo.openOffsets, [0, 30]);
    });

    test('closed: summary from the server, source sent', () async {
      final repo = FakeTriadRepository(closed: {
        'paper': [triadSetupJson(state: 'closed', source: 'paper')],
      }, summary: triadSummaryJson(trades: 9));
      final c = container(repo);
      final sub = c.listen(triadListProvider(TriadList.paper), (_, __) {});
      addTearDown(sub.close);
      final state = await c.read(triadListProvider(TriadList.paper).future);
      expect(repo.closedSources, ['paper']);
      expect(state.items, hasLength(1));
      expect(state.summary!.trades, 9);
    });

    test('a failed next page keeps the list and offers retry', () async {
      final repo = FakeTriadRepository(open: [for (var i = 0; i < 35; i++) triadSetupJson(id: 's$i')])
        ..moreError = const ApiException(ApiErrorKind.server, statusCode: 500);
      final c = container(repo);
      final sub = c.listen(triadListProvider(TriadList.open), (_, __) {});
      addTearDown(sub.close);
      await c.read(triadListProvider(TriadList.open).future);
      final vm = c.read(triadListProvider(TriadList.open).notifier);
      await vm.loadMore();
      expect(c.read(triadListProvider(TriadList.open)).value!.moreFailed, isTrue);
      expect(c.read(triadListProvider(TriadList.open)).value!.items, hasLength(30));
      repo.moreError = null;
      await vm.retryMore();
      expect(c.read(triadListProvider(TriadList.open)).value!.items, hasLength(35));
    });
  });
}
