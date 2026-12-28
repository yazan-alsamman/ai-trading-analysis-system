// MOBILE-AI-TRADES: the data side of "I took this trade" + "AI trades I took":
// the repository on the fake Dio adapter (201 vs 200, 409, undo 204 / 404 / 409,
// paging, every error code), the failure texts, the summary of the loaded page,
// and the take / undo actions (busy, offline, store). Never the real network.

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/database/user_cache_guard.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/widgets/direction_badge.dart';
import 'package:trading_app/features/ai_trades/data/ai_trades_repository.dart';
import 'package:trading_app/features/ai_trades/models/ai_trade.dart';
import 'package:trading_app/features/ai_trades/models/ai_trades_failure.dart';
import 'package:trading_app/features/ai_trades/view_models/ai_trades_view_models.dart';
import 'package:trading_app/features/ai_trades/widgets/ai_trades_failure_text.dart';
import 'package:trading_app/features/signals/models/ai_setup.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/test_app.dart';

const _id = 'xauusd-intraday-buy:1h:low:202610211400:2400.5';

ApiAiTradesRepository _repo(FakeAiSetupsServer server) => ApiAiTradesRepository(fakeApiClient(server.adapter));

/// The failure a call ends with (or null)
Future<Object?> _failure(Future<Object?> Function() call) async {
  try {
    await call();
    return null;
  } catch (e) {
    return e;
  }
}

class _Online extends NetworkStatusViewModel {
  @override
  NetworkStatus build() => NetworkStatus.online;
}

class _Offline extends NetworkStatusViewModel {
  @override
  NetworkStatus build() => NetworkStatus.offline;
}

ProviderContainer _container(FakeAiSetupsServer server, {bool offline = false}) {
  final c = ProviderContainer(overrides: [
    aiTradesRepositoryProvider.overrideWithValue(_repo(server)),
    cacheOwnerProvider.overrideWithValue('u1'),
    networkStatusProvider.overrideWith(offline ? _Offline.new : _Online.new),
  ]);
  addTearDown(c.dispose);
  return c;
}

void main() {
  final en = AppLocalizations(const Locale('en'));

  group('repository: take', () {
    test('201 the first time: created, every TakeRead field, the body has lots + entry_price only', () async {
      final server = FakeAiSetupsServer();
      final result = await _repo(server).take(_id, lots: 0.12, entryPrice: 2401.25);
      expect(result.created, isTrue);
      expect(result.take.setupId, _id);
      expect(result.take.lots, 0.12);
      expect(result.take.entryPrice, 2401.25);
      expect(result.take.riskAmount, 112.5);
      expect(result.take.takenAt, kTestNow.toUtc());
      expect(result.take.closedAt, isNull);
      expect(result.take.realizedR, isNull);
      final sent = server.sent('POST', '/ai/setups/$_id/take').single;
      expect(sent.data, {'lots': 0.12, 'entry_price': 2401.25});
      // the id has ':' → encoded in the path
      expect(sent.uri.path, contains(Uri.encodeComponent(_id)));
    });

    test('no lots / price → no body (the server uses the stored size)', () async {
      final server = FakeAiSetupsServer();
      await _repo(server).take(_id);
      expect(server.sent('POST', '/take').single.data, isNull);
    });

    test('200 when already taken: the same take, created false', () async {
      final server = FakeAiSetupsServer(takes: {_id: aiTakeJson(setupId: _id, lots: 0.3)});
      final result = await _repo(server).take(_id, lots: 0.5);
      expect(result.created, isFalse);
      expect(result.take.lots, 0.3);
    });

    test('409 when the setup is not ARMED or ACTIVE', () async {
      for (final state in ['DEVELOPING', 'CLOSED', 'EXPIRED', 'INVALIDATED']) {
        final server = FakeAiSetupsServer(setupStates: {_id: state});
        final error = await _failure(() => _repo(server).take(_id));
        expect(error, isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.conflict), reason: state);
        expect(aiTradesFailureText(en, error!, AiTradesAction.take),
            'This setup can’t be recorded any more: it is no longer armed or active.');
      }
      // ARMED and ACTIVE are allowed
      for (final state in ['ARMED', 'ACTIVE']) {
        final server = FakeAiSetupsServer(setupStates: {_id: state});
        expect((await _repo(server).take(_id)).created, isTrue, reason: state);
      }
    });

    test('an unreadable answer → server error', () async {
      final server = FakeAiSetupsServer()..fail = (o) => const FakeReply(201, {'lots': 1});
      final error = await _failure(() => _repo(server).take(_id));
      expect(error, isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server));
    });
  });

  group('repository: undo', () {
    test('204 → removed', () async {
      final server = FakeAiSetupsServer(takes: {_id: aiTakeJson(setupId: _id)});
      expect(await _repo(server).untake(_id), isTrue);
      expect(server.takes, isEmpty);
    });

    test('404 (not taken) → false, no error', () async {
      expect(await _repo(FakeAiSetupsServer()).untake(_id), isFalse);
    });

    test('409 after the setup ended → conflict, "final" text', () async {
      final server = FakeAiSetupsServer(takes: {_id: aiTakeJson(setupId: _id)}, setupStates: {_id: 'CLOSED'});
      final error = await _failure(() => _repo(server).untake(_id));
      expect(error, isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.conflict));
      expect(aiTradesFailureText(en, error!, AiTradesAction.untake),
          'This setup has ended, so its record is final and can’t be undone.');
      expect(server.takes, hasLength(1));
    });
  });

  group('repository: trades', () {
    test('parses open and closed rows; a broken item is dropped; paging offsets', () async {
      final server = FakeAiSetupsServer(trades: [
        aiTradeJson(setupId: 'a', state: 'ACTIVE'),
        aiTradeJson(
          setupId: 'b',
          state: 'CLOSED',
          direction: 'sell',
          closedAt: kTestNow,
          realizedR: 1.5,
          pnl: 168.75,
        ),
        {'setup_id': 'broken'},
        aiTradeJson(setupId: 'c', state: 'EXPIRED', realizedR: null),
      ]);
      final page = await _repo(server).trades(limit: 3);
      expect(page.items.map((t) => t.setupId), ['a', 'b']);
      expect(page.total, 4);
      expect(page.nextOffset, 3);
      expect(page.hasMore, isTrue);
      final open = page.items[0];
      expect((open.state, open.isClosed, open.direction), (AiSetupState.active, false, SignalDirection.long));
      expect((open.entry, open.sl, open.tp, open.instrumentId), (2400.5, 2396.0, 2407.25, kTestGoldId));
      final closed = page.items[1];
      expect((closed.state, closed.isClosed, closed.direction), (AiSetupState.closed, true, SignalDirection.short));
      expect((closed.take.realizedR, closed.take.pnl, closed.take.closeReason), (1.5, 168.75, 'tp_hit'));
      final q = server.sent('GET', '/me/ai/trades').single.uri.queryParameters;
      expect((q['limit'], q['offset']), ('3', '0'));

      final next = await _repo(server).trades(offset: 3, limit: 3);
      expect(next.items.map((t) => t.setupId), ['c']);
      expect(next.items.single.isClosed, isTrue); // EXPIRED = final, even without closed_at
      expect(next.hasMore, isFalse);
    });

    test('a body that is not a page → server error', () async {
      final server = FakeAiSetupsServer(tradesReply: const FakeReply(200, {'nope': true}));
      final error = await _failure(() => _repo(server).trades());
      expect(error, isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server));
    });

    test('aiTradeFromJson: unknown state kept as raw; no direction → dropped', () {
      final t = aiTradeFromJson(Json(aiTradeJson(setupId: 'x', state: 'PAUSED')))!;
      expect((t.state, t.stateRaw), (AiSetupState.unknown, 'PAUSED'));
      expect(aiTradeFromJson(Json(aiTradeJson(setupId: 'x', direction: 'flat'))), isNull);
    });
  });

  group('every error code → a state and a text', () {
    Future<AiTradesFailure> failureFor(FakeReply reply) async {
      final server = FakeAiSetupsServer(tradesReply: reply);
      return aiTradesFailureFrom((await _failure(() => _repo(server).trades()))!);
    }

    test('401 / 403 / 404 / 409 / 422 / 429 / 503 / 500 / offline / timeout', () async {
      final cases = <FakeReply, (AiTradesFailureKind, String, bool)>{
        const FakeReply(401, {'detail': 'Not authenticated'}): (
          AiTradesFailureKind.sessionEnded,
          'Your session ended. Sign in again.',
          false,
        ),
        const FakeReply(403, {'detail': 'Forbidden'}): (
          AiTradesFailureKind.forbidden,
          'Your account can’t use AI trades.',
          false,
        ),
        const FakeReply(404, {'detail': 'Not found'}): (AiTradesFailureKind.notFound, 'This setup wasn’t found.', false),
        const FakeReply(409, {'detail': 'changed'}): (
          AiTradesFailureKind.conflict,
          'Something changed on the server. Try again.',
          true,
        ),
        const FakeReply(422, {
          'detail': [
            {'loc': ['query', 'limit'], 'msg': 'too big'},
          ],
        }): (AiTradesFailureKind.invalid, 'The server couldn’t use these values. Check the size and price.', true),
        const FakeReply(429, {'detail': 'Rate limit exceeded'}, {'Retry-After': '30'}): (
          AiTradesFailureKind.rateLimited,
          'Too many requests. Try again in 30 s.',
          true,
        ),
        const FakeReply(503, {'detail': 'AI setups are off'}): (
          AiTradesFailureKind.unavailable,
          'This feature is turned off on the server right now. Try again later.',
          true,
        ),
        const FakeReply(500, {'detail': 'boom'}): (
          AiTradesFailureKind.generic,
          'Your AI trades couldn’t be loaded.',
          true,
        ),
        FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'no route')): (
          AiTradesFailureKind.offline,
          'Connect to the internet to see your AI trades.',
          true,
        ),
        FakeReply.fail((o) => DioException.receiveTimeout(timeout: const Duration(seconds: 1), requestOptions: o)): (
          AiTradesFailureKind.timeout,
          en.apiErrTimeout,
          true,
        ),
      };
      for (final MapEntry(key: reply, value: (kind, text, canRetry)) in cases.entries) {
        final failure = await failureFor(reply);
        expect(failure.kind, kind, reason: '${reply.status}');
        expect(aiTradesFailureText(en, failure, AiTradesAction.load), text, reason: '${reply.status}');
        expect(failure.canRetry, canRetry, reason: '${reply.status}');
      }
    });

    test('a known detail.code wins over the generic text', () async {
      final failure = await failureFor(const FakeReply(409, {
        'detail': {'code': 'quota_exceeded', 'message': 'quota'},
      }));
      expect(failure.code, 'quota_exceeded');
      expect(aiTradesFailureText(en, failure, AiTradesAction.take), en.apiErrQuotaExceeded);
    });

    test('Arabic texts exist for every action failure', () {
      final ar = AppLocalizations(const Locale('ar'));
      expect(aiTradesFailureText(ar, const AiTradesFailure(AiTradesFailureKind.conflict), AiTradesAction.take),
          'لم يعد بالإمكان تسجيل هذه الفرصة، فهي لم تعد جاهزة أو نشطة.');
      expect(aiTradesFailureText(ar, const AiTradesFailure(AiTradesFailureKind.offline), AiTradesAction.take),
          'لا يوجد اتصال بالإنترنت. يُرجى المحاولة مجددًا بعد الاتصال.');
    });
  });

  group('summary of the loaded trades only', () {
    AiTrade trade(String id, {String state = 'CLOSED', double? r, DateTime? closedAt}) =>
        aiTradeFromJson(Json(aiTradeJson(setupId: id, state: state, realizedR: r, closedAt: closedAt)))!;

    test('count all; wins / losses / total R from ended trades with a result only', () {
      final s = AiTradesSummary.of([
        trade('a', state: 'ACTIVE'),
        trade('b', r: 1.5, closedAt: kTestNow),
        trade('c', r: -1.0, closedAt: kTestNow),
        trade('d', r: 0),
        trade('e', state: 'EXPIRED'),
        // an open setup with an R (should not happen) is not counted
        trade('f', state: 'ARMED', r: 2),
      ]);
      expect((s.count, s.closed, s.wins, s.losses), (6, 4, 1, 1));
      expect(s.totalR, closeTo(0.5, 1e-9));
    });

    test('no ended trade with a result → no total R', () {
      final s = AiTradesSummary.of([trade('a', state: 'ACTIVE')]);
      expect((s.count, s.wins, s.losses, s.totalR), (1, 0, 0, null));
    });
  });

  group('take / undo actions', () {
    test('take → store knows it, created flag; a second tap while busy is ignored', () async {
      final server = FakeAiSetupsServer();
      final c = _container(server);
      final sub = c.listen(aiTakeActionsProvider(_id), (_, __) {});
      addTearDown(sub.close);
      final actions = c.read(aiTakeActionsProvider(_id).notifier);
      final first = actions.take(lots: 0.2);
      expect(c.read(aiTakeActionsProvider(_id)), isTrue); // busy
      expect(await actions.take(lots: 0.2), isNull); // ignored
      final result = await first;
      expect(result!.created, isTrue);
      expect(c.read(aiTakeActionsProvider(_id)), isFalse);
      expect(c.read(aiTakesStoreProvider)[_id]?.lots, 0.2);
      expect(server.sent('POST', '/take'), hasLength(1));
    });

    test('undo → store says not taken; 404 → false and the store too', () async {
      final server = FakeAiSetupsServer(takes: {_id: aiTakeJson(setupId: _id)});
      final c = _container(server);
      final sub = c.listen(aiTakeActionsProvider(_id), (_, __) {});
      addTearDown(sub.close);
      expect(await c.read(aiTakeActionsProvider(_id).notifier).untake(), isTrue);
      expect(c.read(aiTakesStoreProvider).containsKey(_id), isTrue);
      expect(c.read(aiTakesStoreProvider)[_id], isNull);
      expect(await c.read(aiTakeActionsProvider(_id).notifier).untake(), isFalse);
    });

    test('409 → AiTradesFailure(conflict); busy cleared', () async {
      final server = FakeAiSetupsServer(setupStates: {_id: 'EXPIRED'});
      final c = _container(server);
      final sub = c.listen(aiTakeActionsProvider(_id), (_, __) {});
      addTearDown(sub.close);
      final error = await _failure(() => c.read(aiTakeActionsProvider(_id).notifier).take());
      expect(error, isA<AiTradesFailure>().having((e) => e.kind, 'kind', AiTradesFailureKind.conflict));
      expect(c.read(aiTakeActionsProvider(_id)), isFalse);
      expect(c.read(aiTakesStoreProvider).containsKey(_id), isFalse);
    });

    test('offline → no request at all', () async {
      final server = FakeAiSetupsServer();
      final c = _container(server, offline: true);
      final error = await _failure(() => c.read(aiTakeActionsProvider(_id).notifier).take());
      expect(error, isA<AiTradesFailure>().having((e) => e.kind, 'kind', AiTradesFailureKind.offline));
      final undo = await _failure(() => c.read(aiTakeActionsProvider(_id).notifier).untake());
      expect(undo, isA<AiTradesFailure>());
      expect(server.adapter.requests, isEmpty);
    });
  });

  group('trades view model', () {
    test('pages of 20, Show more appends without duplicates, the store learns every take', () async {
      final server = FakeAiSetupsServer(trades: [
        for (var i = 0; i < 25; i++) aiTradeJson(setupId: 's$i', takenAt: kTestNow.subtract(Duration(hours: i))),
      ]);
      final c = _container(server);
      final sub = c.listen(aiTradesViewModelProvider, (_, __) {});
      addTearDown(sub.close);
      final first = await c.read(aiTradesViewModelProvider.future);
      expect((first.items.length, first.total, first.hasMore), (20, 25, true));
      await c.read(aiTradesViewModelProvider.notifier).loadMore();
      final all = c.read(aiTradesViewModelProvider).value!;
      expect((all.items.length, all.hasMore), (25, false));
      expect(all.items.map((t) => t.setupId).toSet(), hasLength(25));
      expect(c.read(aiTakesStoreProvider), hasLength(25));
      final offsets = [for (final r in server.sent('GET', '/me/ai/trades')) r.uri.queryParameters['offset']];
      expect(offsets, ['0', '20']);
    });

    test('Show more failing keeps the list and remembers the error', () async {
      final server = FakeAiSetupsServer(trades: [for (var i = 0; i < 25; i++) aiTradeJson(setupId: 's$i')]);
      final c = _container(server);
      final sub = c.listen(aiTradesViewModelProvider, (_, __) {});
      addTearDown(sub.close);
      await c.read(aiTradesViewModelProvider.future);
      server.tradesReply = const FakeReply(500, {'detail': 'boom'});
      await c.read(aiTradesViewModelProvider.notifier).loadMore();
      final state = c.read(aiTradesViewModelProvider).value!;
      expect((state.items.length, state.loadingMore), (20, false));
      expect(state.loadMoreError, isA<ApiException>());
    });
  });
}
