// MOBILE-07: the data side of strategy activations + live signals + trade plans:
// the repository on the fake Dio adapter (JSON parsing, bodies, every error code),
// the failure texts (EN + AR), the activations view model (activate, duplicate,
// pause with rollback, delete + undo, offline = no request) and the signals view
// model (plans matched to signals, plans failing on their own, paging). Never the
// real network.

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/data/network_status.dart';
import 'package:trading_app/core/database/user_cache_guard.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/notifications/data/notifications_repository.dart';
import 'package:trading_app/features/notifications/models/push_message.dart';
import 'package:trading_app/features/strategy_signals/models/strategy_signals_failure.dart';
import 'package:trading_app/features/strategy_signals/models/strategy_signals_models.dart';
import 'package:trading_app/features/strategy_signals/view_models/strategy_activations_view_model.dart';
import 'package:trading_app/features/strategy_signals/view_models/strategy_signals_view_model.dart';
import 'package:trading_app/features/strategy_signals/widgets/strategy_signals_text.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart';
import '../../helpers/fake_api.dart';
import '../../helpers/fake_strategy_signals.dart';
import '../../helpers/test_app.dart';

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

ProviderContainer _container(FakeStrategySignalsServer server, {bool offline = false}) {
  final c = ProviderContainer(overrides: [
    ...strategySignalsOverrides(server),
    cacheOwnerProvider.overrideWithValue('u1'),
    networkStatusProvider.overrideWith(offline ? _Offline.new : _Online.new),
  ]);
  addTearDown(c.dispose);
  return c;
}

const _draft = ActivationDraft(
  strategyKey: 'ma_crossover',
  instrumentId: kTestGoldId,
  timeframe: '1h',
  params: {'fast': 9, 'slow': 21, 'adx_min': 0.0},
  name: '  Gold trend  ',
  notify: false,
);

FakeReply _reply(int status, {Object? body, Map<String, String> headers = const {}}) => FakeReply(status, body, headers);

void main() {
  final en = AppLocalizations(const Locale('en'));
  final ar = AppLocalizations(const Locale('ar'));

  group('repository: activations', () {
    test('GET /me/strategies parses every field; unreadable items are dropped', () async {
      final server = FakeStrategySignalsServer(activations: [
        activationJson(name: 'Gold trend', riskOverride: {'sizing': {'risk_pct': 0.5}}),
        {'id': 'broken'},
        activationJson(id: 'act-2', strategyKey: 'custom:abc', params: const {}, timeframe: '4h', isActive: false, notify: false),
      ]);
      final list = await server.repository.activations();
      expect(list.map((a) => a.id), ['act-1', 'act-2']);
      final a = list.first;
      expect(a.strategyKey, 'ma_crossover');
      expect(a.params, {'fast': 9, 'slow': 21, 'adx_min': 0.0});
      expect(a.instrumentId, kTestGoldId);
      expect(a.timeframe, Timeframe.h1);
      expect(a.name, 'Gold trend');
      expect(a.isActive, isTrue);
      expect(a.notify, isTrue);
      expect(a.riskOverride, isNotNull);
      final b = list.last;
      expect(b.timeframe, Timeframe.h4);
      expect(b.params, isEmpty);
      expect(b.isActive, isFalse);
      expect(b.notify, isFalse);
      expect(b.name, isNull);
    });

    test('POST /me/strategies sends the documented body (name trimmed) → 201', () async {
      final server = FakeStrategySignalsServer();
      final created = await server.repository.activate(_draft);
      expect(created.name, 'Gold trend');
      expect(created.notify, isFalse);
      final body = server.sent('POST', '/me/strategies').single.data as Map;
      expect(body, {
        'strategy_key': 'ma_crossover',
        'instrument_id': kTestGoldId,
        'timeframe': '1h',
        'params': {'fast': 9, 'slow': 21, 'adx_min': 0.0},
        'name': 'Gold trend',
        'is_active': true,
        'notify': false,
      });
    });

    test('an empty name and no risk override are left out of the body', () async {
      final server = FakeStrategySignalsServer();
      await server.repository.activate(const ActivationDraft(strategyKey: 'custom:abc', instrumentId: kTestGoldId, timeframe: '15m', name: ' '));
      final body = server.sent('POST', '/me/strategies').single.data as Map;
      expect(body.containsKey('name'), isFalse);
      expect(body.containsKey('risk_override'), isFalse);
      expect(body['params'], isEmpty, reason: 'custom strategies are activated with params = {}');
    });

    test('409 duplicate (detail is a plain string, no code)', () async {
      final server = FakeStrategySignalsServer(activations: [activationJson()]);
      final error = await _failure(() => server.repository.activate(_draft));
      expect(error, isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.conflict).having((e) => e.code, 'code', isNull));
      expect(strategySignalsFailureFrom(error!).kind, StrategySignalsFailureKind.duplicate);
      expect(strategySignalsFailureText(en, error, LiveAction.activate),
          'This strategy is already active with these settings on this timeframe.');
      expect(strategySignalsFailureText(ar, error, LiveAction.activate), 'هذه الاستراتيجية مفعّلة مسبقًا بالإعدادات نفسها على هذا الإطار.');
    });

    test('400 = the activation limit (20)', () async {
      final server = FakeStrategySignalsServer(
        activations: [for (var i = 0; i < 20; i++) activationJson(id: 'a$i', timeframe: 'x$i')],
      );
      final error = await _failure(() => server.repository.activate(_draft));
      expect(strategySignalsFailureFrom(error!).kind, StrategySignalsFailureKind.limitReached);
      expect(strategySignalsFailureText(en, error, LiveAction.activate), 'The limit is 20 activations. Delete one to add another.');
    });

    test('PATCH sends only the given fields; an empty name clears it (null)', () async {
      final server = FakeStrategySignalsServer(activations: [activationJson(name: 'Old')]);
      final paused = await server.repository.update('act-1', isActive: false);
      expect(paused.isActive, isFalse);
      expect(server.sent('PATCH', '/me/strategies/act-1').last.data, {'is_active': false});
      await server.repository.update('act-1', notify: false);
      expect(server.sent('PATCH', '/me/strategies/act-1').last.data, {'notify': false});
      final cleared = await server.repository.update('act-1', name: '  ');
      expect(server.sent('PATCH', '/me/strategies/act-1').last.data, {'name': null});
      expect(cleared.name, isNull);
    });

    test('DELETE → 204; 404 for an unknown activation', () async {
      final server = FakeStrategySignalsServer(activations: [activationJson()]);
      await server.repository.deactivateForever('act-1');
      expect(server.activations, isEmpty);
      final error = await _failure(() => server.repository.deactivateForever('act-1'));
      expect(strategySignalsFailureFrom(error!).kind, StrategySignalsFailureKind.notFound);
    });

    test('a body that is not a list → server error', () async {
      final server = FakeStrategySignalsServer()..fail = (_) => _reply(200, body: {'items': []});
      final error = await _failure(() => server.repository.activations());
      expect(error, isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server));
    });
  });

  group('repository: signals + plans', () {
    test('GET /signals?mine=true&limit&offset parses SignalRead; unreadable items dropped', () async {
      final server = FakeStrategySignalsServer(signals: [
        liveSignalJson(),
        {'id': 'x', 'side': 'up'},
        liveSignalJson(id: 'sig-2', side: 'sell', price: 2400.1, timeframe: '15m'),
      ]);
      final page = await server.repository.signals();
      expect(page.items.map((s) => s.id), ['sig-1', 'sig-2']);
      expect(page.total, 3);
      expect(page.nextOffset, 3);
      expect(page.items.first.side, LiveSignalSide.buy);
      expect(page.items.first.price, 2412.35);
      expect(page.items.first.barTime, kTestNow.subtract(const Duration(hours: 1)));
      expect(page.items.last.side, LiveSignalSide.sell);
      expect(page.items.last.timeframe, Timeframe.m15);
      final q = server.sent('GET', '/signals').single.uri.queryParameters;
      expect(q, {'mine': 'true', 'limit': '20', 'offset': '0'});
    });

    test('GET /me/signal-plans parses the plan (targets, lots, risk, R:R, invalid reason)', () async {
      final signal = liveSignalJson();
      final server = FakeStrategySignalsServer(plans: [
        signalPlanJson(signal),
        signalPlanJson(liveSignalJson(id: 'sig-9'), plan: tradePlanJson(invalidReason: 'size_below_min', lots: 0, lotsFeasible: false)),
        {'id': 'broken', 'plan': {}},
      ]);
      final page = await server.repository.plans();
      expect(page.items, hasLength(2));
      final p = page.items.first;
      expect(p.signal.id, 'sig-1');
      expect(p.userStrategyId, 'act-1');
      expect(p.plan.entryRef, 2412.35);
      expect(p.plan.stop, 2398.10);
      expect(p.plan.targets.map((t) => t.price), [2426.60, 2440.85]);
      expect(p.plan.targets.first.r, 1.0);
      expect(p.plan.targets.first.closePct, 50.0);
      expect(p.plan.lots, 0.07);
      expect(p.plan.riskAmount, 99.75);
      expect(p.plan.riskPct, 1.0);
      expect(p.plan.rr, 1.0);
      expect(p.plan.currency, 'USD');
      expect(p.plan.accountSize, 10000.0);
      expect(p.plan.isValid, isTrue);
      expect(page.items.last.plan.invalidReason, 'size_below_min');
      expect(page.items.last.plan.lotsFeasible, isFalse);
      expect(server.sent('GET', '/me/signal-plans').single.uri.queryParameters, {'limit': '100', 'offset': '0'});
    });
  });

  group('every error code → the failure kind and a calm text', () {
    final cases = <FakeReply, StrategySignalsFailureKind>{
      _reply(401, body: {'detail': 'Not authenticated'}): StrategySignalsFailureKind.sessionEnded,
      _reply(403, body: {'detail': 'Missing scope'}): StrategySignalsFailureKind.forbidden,
      _reply(404, body: {'detail': 'Not Found'}): StrategySignalsFailureKind.notFound,
      _reply(409, body: {'detail': 'dup'}): StrategySignalsFailureKind.duplicate,
      _reply(400, body: {'detail': 'At most 20'}): StrategySignalsFailureKind.limitReached,
      _reply(422, body: {'detail': 'instrument is inactive'}): StrategySignalsFailureKind.invalid,
      _reply(429, body: {'detail': 'Rate limit exceeded'}, headers: {'Retry-After': '12'}): StrategySignalsFailureKind.rateLimited,
      _reply(503, body: {'detail': 'off'}): StrategySignalsFailureKind.unavailable,
      _reply(500, body: {'detail': 'boom'}): StrategySignalsFailureKind.generic,
    };
    for (final MapEntry(key: reply, value: kind) in cases.entries) {
      test('${reply.status} → ${kind.name}', () async {
        final server = FakeStrategySignalsServer()..fail = (_) => reply;
        final error = await _failure(() => server.repository.activations());
        final failure = strategySignalsFailureFrom(error!);
        expect(failure.kind, kind);
        for (final l10n in [en, ar]) {
          final text = strategySignalsFailureText(l10n, error, LiveAction.change);
          expect(text, isNotEmpty);
          expect(text, isNot(contains('boom')), reason: 'never the raw server text');
        }
      });
    }

    test('429 shows the wait in seconds', () async {
      final server = FakeStrategySignalsServer()..fail = (_) => _reply(429, body: {'detail': 'x'}, headers: {'Retry-After': '12'});
      final error = await _failure(() => server.repository.signals());
      expect(strategySignalsFailureText(en, error!, LiveAction.load), contains('12'));
    });

    test('no connection → offline (load text vs action text)', () async {
      final server = FakeStrategySignalsServer()
        ..fail = (_) => FakeReply.fail((o) => DioException(requestOptions: o, type: DioExceptionType.connectionError));
      final error = await _failure(() => server.repository.activations());
      expect(strategySignalsFailureFrom(error!).isOffline, isTrue);
      expect(strategySignalsFailureText(en, error, LiveAction.load), en.ssOfflineBody);
      expect(strategySignalsFailureText(en, error, LiveAction.change), en.ssErrOffline);
    });

    test('a known detail.code wins over the status', () async {
      final server = FakeStrategySignalsServer()..fail = (_) => _reply(429, body: {'detail': {'code': 'quota_exceeded', 'message': 'x'}});
      final error = await _failure(() => server.repository.activations());
      expect(strategySignalsFailureText(en, error!, LiveAction.change), en.apiErrQuotaExceeded);
    });

    test('only 401 / 403 / 404 cannot be retried', () {
      for (final kind in StrategySignalsFailureKind.values) {
        final noRetry = {
          StrategySignalsFailureKind.sessionEnded,
          StrategySignalsFailureKind.forbidden,
          StrategySignalsFailureKind.notFound,
        }.contains(kind);
        expect(StrategySignalsFailure(kind).canRetry, !noRetry, reason: kind.name);
      }
    });
  });

  group('activations view model', () {
    test('activate adds it; a duplicate is 409 and the list stays', () async {
      final server = FakeStrategySignalsServer();
      final c = _container(server);
      expect(await c.read(strategyActivationsProvider.future), isEmpty);
      await c.read(strategyActivationsProvider.notifier).activate(_draft);
      expect(c.read(strategyActivationsProvider).value, hasLength(1));
      final error = await _failure(() => c.read(strategyActivationsProvider.notifier).activate(_draft));
      expect((error! as StrategySignalsFailure).kind, StrategySignalsFailureKind.duplicate);
      expect(c.read(strategyActivationsProvider).value, hasLength(1));
    });

    test('activationFor matches key + instrument + timeframe + params', () async {
      final server = FakeStrategySignalsServer(activations: [activationJson()]);
      final c = _container(server);
      final list = await c.read(strategyActivationsProvider.future);
      ActivationQuery q({Timeframe tf = Timeframe.h1, Map<String, num> params = const {'fast': 9, 'slow': 21, 'adx_min': 0}}) =>
          (strategyKey: 'ma_crossover', instrumentId: kTestGoldId, timeframe: tf, params: params);
      expect(activationFor(list, q()), isNotNull);
      expect(activationFor(list, q(tf: Timeframe.h4)), isNull);
      expect(activationFor(list, q(params: const {'fast': 12, 'slow': 21, 'adx_min': 0})), isNull);
    });

    test('pause is optimistic; a failure puts it back', () async {
      final server = FakeStrategySignalsServer(activations: [activationJson()]);
      final c = _container(server);
      await c.read(strategyActivationsProvider.future);
      await c.read(strategyActivationsProvider.notifier).setActive('act-1', false);
      expect(c.read(strategyActivationsProvider).value!.single.isActive, isFalse);
      server.fail = (o) => o.method == 'PATCH' ? _reply(500, body: {'detail': 'x'}) : null;
      final future = c.read(strategyActivationsProvider.notifier).setActive('act-1', true);
      expect(c.read(strategyActivationsProvider).value!.single.isActive, isTrue, reason: 'shown at once');
      expect(await _failure(() => future), isA<StrategySignalsFailure>());
      expect(c.read(strategyActivationsProvider).value!.single.isActive, isFalse, reason: 'rolled back');
    });

    test('a 404 on change removes the activation (deleted elsewhere)', () async {
      final server = FakeStrategySignalsServer(activations: [activationJson()]);
      final c = _container(server);
      await c.read(strategyActivationsProvider.future);
      server.activations.clear();
      final error = await _failure(() => c.read(strategyActivationsProvider.notifier).setNotify('act-1', false));
      expect((error! as StrategySignalsFailure).kind, StrategySignalsFailureKind.notFound);
      expect(c.read(strategyActivationsProvider).value, isEmpty);
    });

    test('delete then undo re-creates it with POST and the same fields', () async {
      final server = FakeStrategySignalsServer(activations: [
        activationJson(name: 'Gold trend', notify: false, isActive: false, riskOverride: {'sizing': {'risk_pct': 0.5}}),
      ]);
      final c = _container(server);
      await c.read(strategyActivationsProvider.future);
      final removed = await c.read(strategyActivationsProvider.notifier).remove('act-1');
      expect(removed!.id, 'act-1');
      expect(c.read(strategyActivationsProvider).value, isEmpty);
      expect(server.sent('DELETE', '/me/strategies/act-1'), hasLength(1));
      final restored = await c.read(strategyActivationsProvider.notifier).restore(removed);
      expect(restored.id, isNot('act-1'), reason: 'a new activation');
      expect(c.read(strategyActivationsProvider).value!.single.name, 'Gold trend');
      final body = server.sent('POST', '/me/strategies').single.data as Map;
      expect(body['name'], 'Gold trend');
      expect(body['notify'], isFalse);
      expect(body['is_active'], isFalse);
      expect(body['timeframe'], '1h');
      expect(body['params'], {'fast': 9, 'slow': 21, 'adx_min': 0.0});
      expect(body['risk_override'], {'sizing': {'risk_pct': 0.5}});
    });

    test('offline: no request at all', () async {
      final server = FakeStrategySignalsServer(activations: [activationJson()]);
      final c = _container(server, offline: true);
      await c.read(strategyActivationsProvider.future);
      final before = server.adapter.requests.length;
      for (final call in <Future<Object?> Function()>[
        () => c.read(strategyActivationsProvider.notifier).activate(_draft),
        () => c.read(strategyActivationsProvider.notifier).setActive('act-1', false),
        () => c.read(strategyActivationsProvider.notifier).remove('act-1'),
      ]) {
        final error = await _failure(call);
        expect((error! as StrategySignalsFailure).kind, StrategySignalsFailureKind.offline);
      }
      expect(server.adapter.requests.length, before);
      expect(c.read(strategyActivationsProvider).value!.single.isActive, isTrue);
    });
  });

  group('signals view model', () {
    test('plans are matched to their signals; a signal without a plan has none', () async {
      final s1 = liveSignalJson();
      final s2 = liveSignalJson(id: 'sig-2', barTime: kTestNow.subtract(const Duration(hours: 2)));
      final server = FakeStrategySignalsServer(signals: [s1, s2], plans: [signalPlanJson(s1)]);
      final c = _container(server);
      final state = await c.read(strategySignalsViewModelProvider.future);
      expect(state.items.map((s) => s.id), ['sig-1', 'sig-2']);
      expect(state.planFor('sig-1')?.plan.stop, 2398.10);
      expect(state.planFor('sig-2'), isNull);
      expect(state.plansFailed, isFalse);
    });

    test('plans failing: the signals still show, flagged', () async {
      final server = FakeStrategySignalsServer(signals: [liveSignalJson()])
        ..fail = (o) => o.uri.path.endsWith('/me/signal-plans') ? _reply(500, body: {'detail': 'x'}) : null;
      final c = _container(server);
      final state = await c.read(strategySignalsViewModelProvider.future);
      expect(state.items, hasLength(1));
      expect(state.plansFailed, isTrue);
    });

    test('signals failing → the screen error (503 = feature off)', () async {
      final server = FakeStrategySignalsServer()..fail = (_) => _reply(503, body: {'detail': 'off'});
      final c = _container(server);
      final error = await _failure(() => c.read(strategySignalsViewModelProvider.future));
      expect((error! as StrategySignalsFailure).kind, StrategySignalsFailureKind.unavailable);
    });

    test('Show more loads the next page and walks the plans along', () async {
      final signals = [
        for (var i = 0; i < 25; i++) liveSignalJson(id: 's$i', barTime: kTestNow.subtract(Duration(hours: i + 1))),
      ];
      final server = FakeStrategySignalsServer(signals: signals, plans: [for (final s in signals) signalPlanJson(s)]);
      final c = _container(server);
      c.listen(strategySignalsViewModelProvider, (_, __) {});
      final first = await c.read(strategySignalsViewModelProvider.future);
      expect(first.items, hasLength(20));
      expect(first.hasMore, isTrue);
      await c.read(strategySignalsViewModelProvider.notifier).loadMore();
      final all = c.read(strategySignalsViewModelProvider).value!;
      expect(all.items, hasLength(25));
      expect(all.hasMore, isFalse);
      expect(all.planFor('s24'), isNotNull);
      expect(server.sent('GET', '/signals').last.uri.queryParameters['offset'], '20');
    });
  });

  group('deep link: a strategy signal notification', () {
    test('push data screen=signal → My strategy signals with the signal id', () {
      final message = PushMessage.fromRemote(data: const {'notification_id': 'n', 'type': 'signal', 'screen': 'signal', 'signal_id': 'sig-7'});
      expect(pushTarget(message), const StrategySignalTarget('sig-7'));
      // without screen: by type
      expect(pushTarget(PushMessage.fromRemote(data: const {'notification_id': 'n', 'type': 'signal', 'signal_id': 'sig-7'})),
          const StrategySignalTarget('sig-7'));
      // no signal id → the inbox
      expect(pushTarget(PushMessage.fromRemote(data: const {'notification_id': 'n', 'screen': 'signal'})), const InboxTarget());
    });

    test('an inbox row of type signal carries data.signal.id → the same target', () {
      final n = NotificationDto(Json({
        'id': 'n1',
        'type': 'signal',
        'title': 'Buy signal: XAU/USD 1h',
        'body': 'b',
        'created_at': kTestNow.toIso8601String(),
        'data': {
          'signal': liveSignalJson(id: 'sig-7'),
          'instrument': {'symbol': 'XAU/USD'},
        },
      })).toDomain()!;
      expect(n.signalId, 'sig-7');
      expect(notificationTarget(type: n.type, signalId: n.signalId, goldSymbol: true), const StrategySignalTarget('sig-7'));
    });
  });
}
