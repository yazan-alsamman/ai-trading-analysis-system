// R5: the one WebSocket (RealtimeClient). Fake socket + manual clock only:
// no real network, no real wait.

import 'dart:async';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/network/api_config.dart';
import 'package:trading_app/core/network/auth_interceptor.dart';
import 'package:trading_app/core/network/realtime_client.dart';
import 'package:trading_app/core/network/token_store.dart';
import 'package:trading_app/services/secure_storage_service.dart';

import '../../helpers/fake_api.dart';
import '../../helpers/fake_realtime.dart';

const _url = 'ws://187.127.76.76:8080/ws/market';
const _goldId = 'srv-gold';
final _m1 = RealtimeTopic.candles(_goldId, '1m');
final _h1 = RealtimeTopic.candles(_goldId, '1h');

void main() {
  late FakeRealtimeTimers timers;
  late FakeRealtimeConnector connector;
  late List<String> logs;
  late String token;
  late List<String?> refreshCalls;
  late RefreshResult Function() refreshAnswer;

  RealtimeClient build({int jitter = 0}) {
    final client = RealtimeClient(
      url: _url,
      connector: connector.call,
      accessToken: () async => token,
      refreshTokens: (rejected) async {
        refreshCalls.add(rejected);
        final answer = refreshAnswer();
        if (answer == RefreshResult.refreshed) token = 'access-${refreshCalls.length + 1}';
        return answer;
      },
      timers: timers,
      random: FixedRandom(jitter),
      log: logs.add,
    );
    addTearDown(client.dispose);
    return client;
  }

  setUp(() {
    timers = FakeRealtimeTimers();
    connector = FakeRealtimeConnector(timers: timers);
    logs = [];
    token = 'access-1';
    refreshCalls = [];
    refreshAnswer = () => RefreshResult.refreshed;
  });

  group('URL + token', () {
    test('the WebSocket URL is derived from API_BASE_URL (http → ws, https → wss, /api/v1 → /ws/market)', () {
      expect(ApiConfig.webSocketUrlFor('http://187.127.76.76:8080/api/v1'), _url);
      expect(ApiConfig.webSocketUrlFor('https://trading.example.com/api/v1/'), 'wss://trading.example.com/ws/market');
      expect(const ApiConfig(baseUrl: 'http://10.0.2.2:8000/api/v1').webSocketUrl, 'ws://10.0.2.2:8000/ws/market');
    });

    test('connects to that URL with the access token in the query', () async {
      final client = build();
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      final uri = connector.uris.single;
      expect('${uri.scheme}://${uri.host}:${uri.port}${uri.path}', _url);
      expect(uri.queryParameters['token'], 'access-1');
    });

    test('the token never appears in logs, errors or toString', () async {
      const secret = 'eyJhbGciOi.SECRET-PAYLOAD.sig';
      token = secret;
      connector
        ..failures = 1
        ..error = Exception('WebSocketException: Connection to $_url?token=$secret was not upgraded');
      final client = build();
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      expect(logs, isNotEmpty);
      for (final line in [...logs, client.toString()]) {
        expect(line, isNot(contains(secret)));
        expect(line, isNot(contains('SECRET-PAYLOAD')));
      }
      expect(logs.single, contains('token=<redacted>'));
    });

    test('redactToken removes token / access_token / refresh_token / api_key values and the secret itself', () {
      expect(redactToken('ws://h/ws/market?token=abc.def&x=1'), 'ws://h/ws/market?token=<redacted>&x=1');
      expect(redactToken('refresh_token=r1 api_key=tk_9'), 'refresh_token=<redacted> api_key=<redacted>');
      expect(redactToken('bearer zzz', 'zzz'), 'bearer <redacted>');
    });

    test('topic frames follow the contract (candles + instrument_id + timeframe)', () {
      expect(_m1.key, 'candles:srv-gold:1m');
      expect(_m1.subscribeFrame, '{"op":"subscribe","topic":"candles","instrument_id":"srv-gold","timeframe":"1m"}');
      expect(_m1.unsubscribeFrame, contains('"op":"unsubscribe"'));
    });
  });

  group('subscriptions (ref-counted, lazy)', () {
    test('no listener → no connection; the first listener connects', () async {
      final client = build();
      final stream = client.topic(_m1);
      await flushRealtime();
      expect(connector.uris, isEmpty);
      expect(client.state.value, RealtimeState.idle);
      stream.listen((_) {});
      await flushRealtime();
      expect(connector.uris, hasLength(1));
      expect(client.state.value, RealtimeState.connected);
    });

    test('two listeners on one topic = one subscribe; unsubscribe only after the last; disconnect a few s later',
        () async {
      final client = build();
      final a = client.topic(_m1).listen((_) {});
      final b = client.topic(_m1).listen((_) {});
      await flushRealtime();
      final socket = connector.last;
      expect(socket.opsOf('subscribe'), ['candles:srv-gold:1m']);
      expect(client.listenerCount(_m1), 2);

      await a.cancel();
      await flushRealtime();
      expect(socket.opsOf('unsubscribe'), isEmpty);
      await b.cancel();
      await flushRealtime();
      expect(socket.opsOf('unsubscribe'), ['candles:srv-gold:1m']);
      expect(client.activeTopics, isEmpty);
      expect(socket.isOpen, isTrue); // not at once

      await timers.elapse(client.idleDisconnectAfter);
      expect(socket.closedByClient, isTrue);
      expect(client.state.value, RealtimeState.idle);
    });

    test('a new listener within the grace period reuses the open socket', () async {
      final client = build();
      final a = client.topic(_m1).listen((_) {});
      await flushRealtime();
      await a.cancel();
      await timers.elapse(const Duration(seconds: 2));
      client.topic(_h1).listen((_) {});
      await timers.elapse(const Duration(seconds: 10));
      expect(connector.channels, hasLength(1));
      expect(connector.last.isOpen, isTrue);
      expect(connector.last.opsOf('subscribe'), ['candles:srv-gold:1m', 'candles:srv-gold:1h']);
    });

    test('frames reach only the listeners of their topic', () async {
      final client = build();
      final m1 = <Map<String, Object?>>[];
      final h1 = <Map<String, Object?>>[];
      client.topic(_m1).listen(m1.add);
      client.topic(_h1).listen(h1.add);
      await flushRealtime();
      connector.last.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 12, 4, 10), 2650));
      connector.last.push(candleFrame(_goldId, '1h', DateTime.utc(2026, 12, 4, 10), 2651, type: 'snapshot'));
      await flushRealtime();
      expect(m1.single['type'], 'candle');
      expect(h1.single['type'], 'snapshot');
    });

    test('ping every 30 s while connected', () async {
      final client = build();
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      await timers.elapse(const Duration(seconds: 65));
      expect(connector.last.ops.where((o) => o['op'] == 'ping'), hasLength(2));
    });

    test('invalid or unknown messages are dropped, never thrown', () async {
      final client = build();
      final got = <Map<String, Object?>>[];
      client.topic(_m1).listen(got.add, onError: (Object e) => fail('error $e'));
      await flushRealtime();
      final s = connector.last;
      for (final bad in [
        'not json',
        '[1, 2]',
        '"text"',
        '{"type": 5}',
        '{"no_type": true}',
        '{"type": "pong"}',
        '{"type": "heartbeat"}',
        '{"type": "subscribed", "topic": "candles:srv-gold:1m"}',
        '{"type": "candle", "topic": "candles:other:1m", "candle": {}}',
        '{"type": "error", "code": "bad_request", "message": "x"}',
      ]) {
        s.push(bad);
      }
      await flushRealtime();
      // only "subscribed" has our topic; nothing crashed and the socket stays open
      expect(got.map((f) => f['type']), ['subscribed']);
      expect(client.state.value, RealtimeState.connected);
    });
  });

  group('reconnect', () {
    test('after a drop every active topic is subscribed again', () async {
      final client = build();
      client.topic(_m1).listen((_) {});
      client.topic(_h1).listen((_) {});
      await flushRealtime();
      connector.last.push({'type': 'heartbeat'});
      await flushRealtime();
      connector.last.serverClose(1006);
      await flushRealtime();
      expect(client.state.value, RealtimeState.reconnecting);
      await timers.elapse(const Duration(seconds: 1));
      expect(connector.channels, hasLength(2));
      expect(connector.last.opsOf('subscribe'), ['candles:srv-gold:1m', 'candles:srv-gold:1h']);
      expect(client.state.value, RealtimeState.connected);
    });

    test('backoff 1, 2, 4, 8, 16, 30, 30 s (cap) + jitter; reset after a healthy connection', () async {
      connector.failures = 7;
      final client = build(jitter: 200);
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      // 1 + 2 + 4 + 8 + 16 + 30 + 30 s (+ jitter) = the 8th attempt connects
      await timers.elapse(const Duration(seconds: 95));
      final gaps = [
        for (var i = 1; i < connector.attemptsAt.length; i++) connector.attemptsAt[i] - connector.attemptsAt[i - 1],
      ];
      const j = Duration(milliseconds: 200);
      expect(gaps, [
        const Duration(seconds: 1) + j,
        const Duration(seconds: 2) + j,
        const Duration(seconds: 4) + j,
        const Duration(seconds: 8) + j,
        const Duration(seconds: 16) + j,
        const Duration(seconds: 30) + j,
        const Duration(seconds: 30) + j,
      ]);
      expect(client.state.value, RealtimeState.connected);

      // healthy (a server frame) → the next drop waits 1 s again
      connector.last.push({'type': 'heartbeat'});
      await flushRealtime();
      expect(client.attempt, 0);
      final before = connector.attemptsAt.length;
      connector.last.serverClose(1001);
      await flushRealtime();
      await timers.elapse(const Duration(milliseconds: 1199));
      expect(connector.attemptsAt, hasLength(before));
      await timers.elapse(const Duration(milliseconds: 2));
      expect(connector.attemptsAt, hasLength(before + 1));
    });

    test('backoffDelay is capped at 30 s', () {
      expect([for (var i = 0; i < 8; i++) RealtimeClient.backoffDelay(i).inSeconds], [1, 2, 4, 8, 16, 30, 30, 30]);
      expect(RealtimeClient.backoffDelay(60), const Duration(seconds: 30));
    });

    test('4429: waits at least 3 s before reconnecting', () async {
      final client = build();
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      connector.last.serverClose(kRealtimeRateLimited);
      await flushRealtime();
      await timers.elapse(const Duration(milliseconds: 2900));
      expect(connector.channels, hasLength(1));
      await timers.elapse(const Duration(milliseconds: 100));
      expect(connector.channels, hasLength(2));
      expect(client.state.value, RealtimeState.connected);
    });

    test('a silent connection (no frame for 70 s) is replaced', () async {
      final client = build();
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      final first = connector.last;
      await timers.elapse(client.silenceTimeout + const Duration(seconds: 2));
      expect(first.closedByClient, isTrue);
      expect(connector.channels, hasLength(2));
    });
  });

  group('4401 (token)', () {
    test('one refresh (the rejected token is passed), then reconnect at once with the NEW token', () async {
      final client = build();
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      connector.last.push({'type': 'error', 'code': 'token_expired', 'message': 'token expired'});
      connector.last.serverClose(kRealtimeUnauthorized);
      await flushRealtime();
      expect(refreshCalls, ['access-1']);
      expect(connector.channels, hasLength(2)); // no backoff wait
      expect(connector.last.uri.queryParameters['token'], 'access-2');
      expect(connector.last.opsOf('subscribe'), ['candles:srv-gold:1m']);
    });

    test('4401 again right after a refresh: the next refresh waits for the backoff (no loop)', () async {
      final client = build();
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      connector.last.serverClose(kRealtimeUnauthorized);
      await flushRealtime();
      connector.last.serverClose(kRealtimeUnauthorized);
      await flushRealtime();
      expect(refreshCalls, hasLength(1));
      expect(client.state.value, RealtimeState.reconnecting);
      await timers.elapse(const Duration(seconds: 1));
      expect(refreshCalls, hasLength(2));
      expect(connector.channels, hasLength(3));
    });

    test('refresh refused (session ended) → closed, no more attempts', () async {
      refreshAnswer = () => RefreshResult.sessionEnded;
      final client = build();
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      connector.last.serverClose(kRealtimeUnauthorized);
      await flushRealtime();
      await timers.elapse(const Duration(minutes: 5));
      expect(client.state.value, RealtimeState.closed);
      expect(connector.channels, hasLength(1));
    });

    test('refresh unavailable (offline / 5xx) → session kept, reconnect after the backoff with the same token',
        () async {
      refreshAnswer = () => RefreshResult.unavailable;
      final client = build();
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      connector.last.serverClose(kRealtimeUnauthorized);
      await flushRealtime();
      expect(client.state.value, RealtimeState.reconnecting);
      await timers.elapse(const Duration(seconds: 1));
      expect(connector.channels, hasLength(2));
      expect(connector.last.uri.queryParameters['token'], 'access-1');
    });
  });

  group('4401 through the real auth layer (fake Dio)', () {
    late TokenStore tokens;
    late int sessionEnds;

    Future<RealtimeClient> withServer(FakeReply refreshReply) async {
      FlutterSecureStorage.setMockInitialValues({'auth_token': 'old', 'auth_refresh_token': 'r1'});
      tokens = TokenStore(SecureStorageService());
      sessionEnds = 0;
      final adapter = FakeApiAdapter((o) => refreshReply);
      final api = fakeApiClient(adapter, tokens: tokens, onSessionExpired: () async => sessionEnds++);
      final client = RealtimeClient(
        url: _url,
        connector: connector.call,
        accessToken: tokens.accessToken,
        refreshTokens: (rejected) => api.refreshTokens(rejectedAccessToken: rejected),
        timers: timers,
        random: const FixedRandom(),
        log: logs.add,
      );
      addTearDown(client.dispose);
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      connector.last.serverClose(kRealtimeUnauthorized);
      for (var i = 0; i < 10; i++) {
        await flushRealtime();
        await Future<void>.delayed(Duration.zero);
      }
      return client;
    }

    test('refresh OK → the NEW pair is stored and the socket uses the new access token', () async {
      await withServer(FakeReply(200, tokenPairJson('new-access', 'r2')));
      expect(await tokens.accessToken(), 'new-access');
      expect(await tokens.refreshToken(), 'r2');
      expect(connector.last.uri.queryParameters['token'], 'new-access');
      expect(sessionEnds, 0);
    });

    for (final status in [400, 401]) {
      test('refresh answered $status → the existing sign-out rule (tokens cleared, session ended)', () async {
        final client = await withServer(FakeReply(status, const {'detail': 'invalid refresh token'}));
        expect(sessionEnds, 1);
        expect(await tokens.refreshToken(), isNull);
        expect(client.state.value, RealtimeState.closed);
      });
    }

    for (final status in [500, 503]) {
      test('refresh answered $status → session kept, tokens unchanged, reconnecting', () async {
        final client = await withServer(FakeReply(status, const {'detail': 'down'}));
        expect(sessionEnds, 0);
        expect(await tokens.refreshToken(), 'r1');
        expect(client.state.value, RealtimeState.reconnecting);
      });
    }
  });

  group('lifecycle', () {
    test('background: the socket closes and stays closed; foreground: a fresh connection + subscribe', () async {
      final client = build();
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      final first = connector.last;
      client.setActive(false);
      await flushRealtime();
      expect(first.closedByClient, isTrue);
      expect(client.state.value, RealtimeState.idle);
      await timers.elapse(const Duration(minutes: 10));
      expect(connector.channels, hasLength(1));

      client.setActive(true);
      await flushRealtime();
      expect(connector.channels, hasLength(2));
      expect(connector.last.opsOf('subscribe'), ['candles:srv-gold:1m']);
      expect(client.state.value, RealtimeState.connected);
    });

    test('background while waiting to reconnect cancels the retry', () async {
      final client = build();
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      connector.last.serverClose(1006);
      await flushRealtime();
      client.setActive(false);
      await timers.elapse(const Duration(minutes: 1));
      expect(connector.channels, hasLength(1));
    });

    test('dispose (logout): socket closed, state closed, listeners done, later frames ignored', () async {
      final client = build();
      final got = <Map<String, Object?>>[];
      var done = false;
      client.topic(_m1).listen(got.add, onDone: () => done = true);
      await flushRealtime();
      final socket = connector.last;
      client.dispose();
      await flushRealtime();
      expect(socket.closedByClient, isTrue);
      expect(client.state.value, RealtimeState.closed);
      expect(done, isTrue);
      socket.push(candleFrame(_goldId, '1m', DateTime.utc(2026, 12, 4, 10), 2650));
      await timers.elapse(const Duration(minutes: 1));
      expect(got, isEmpty);
      expect(connector.channels, hasLength(1));
      // a listener after dispose gets nothing and opens nothing
      client.topic(_h1).listen((_) {});
      await flushRealtime();
      expect(connector.channels, hasLength(1));
    });

    test('a connection that completes after dispose is closed at once', () async {
      final gate = Completer<void>();
      final client = RealtimeClient(
        url: _url,
        connector: (uri) async {
          await gate.future;
          return connector.call(uri);
        },
        accessToken: () async => token,
        refreshTokens: (_) async => RefreshResult.refreshed,
        timers: timers,
        log: logs.add,
      );
      client.topic(_m1).listen((_) {});
      await flushRealtime();
      client.dispose();
      gate.complete();
      await flushRealtime();
      expect(connector.last.closedByClient, isTrue);
      expect(client.state.value, RealtimeState.closed);
    });
  });
}
