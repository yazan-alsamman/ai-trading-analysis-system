// R5: fakes for the WebSocket client: a fake socket, a fake connector and a
// manual clock for its timers. Never the real network, never a real wait.

import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:trading_app/core/network/realtime_client.dart';

/// Lets microtasks (stream events, awaited futures) run, with no real wait.
Future<void> flushRealtime() async {
  for (var i = 0; i < 30; i++) {
    await Future<void>.value();
  }
}

/// A manual clock for [RealtimeTimers]: nothing fires until [elapse].
final class FakeRealtimeTimers implements RealtimeTimers {
  Duration now = Duration.zero;
  final List<_FakeTimer> _timers = [];

  @override
  Timer after(Duration delay, void Function() callback) => _add(delay, callback, null);

  @override
  Timer every(Duration period, void Function() callback) => _add(period, callback, period);

  Timer _add(Duration delay, void Function() callback, Duration? period) {
    final timer = _FakeTimer(now + delay, callback, period);
    _timers.add(timer);
    return timer;
  }

  /// Moves the clock by [by], firing every due timer in order.
  Future<void> elapse(Duration by) async {
    final target = now + by;
    while (true) {
      final due = _timers.where((t) => t.isActive && t.due <= target).toList()
        ..sort((a, b) => a.due.compareTo(b.due));
      if (due.isEmpty) break;
      final next = due.first;
      now = next.due;
      next.fire();
      await flushRealtime();
    }
    now = target;
    await flushRealtime();
  }
}

final class _FakeTimer implements Timer {
  _FakeTimer(this.due, this._callback, this._period);

  Duration due;
  final void Function() _callback;
  final Duration? _period;
  bool _active = true;
  int _ticks = 0;

  void fire() {
    _ticks++;
    final period = _period;
    if (period == null) {
      _active = false;
    } else {
      due += period;
    }
    _callback();
  }

  @override
  void cancel() => _active = false;

  @override
  bool get isActive => _active;

  @override
  int get tick => _ticks;
}

/// Jitter: always [value] ms (0 = none).
final class FixedRandom implements Random {
  const FixedRandom([this.value = 0]);

  final int value;

  @override
  int nextInt(int max) => min(value, max - 1);

  @override
  double nextDouble() => 0;

  @override
  bool nextBool() => false;
}

/// One fake socket. [push] = a server frame, [serverClose] = the server closes.
final class FakeRealtimeChannel implements RealtimeChannel {
  FakeRealtimeChannel(this.uri);

  final Uri uri;
  final StreamController<String> _server = StreamController<String>();
  final List<String> sent = [];
  int? _closeCode;
  bool closedByClient = false;

  @override
  Stream<String> get frames => _server.stream;

  @override
  int? get closeCode => _closeCode;

  bool get isOpen => !_server.isClosed;

  @override
  void send(String frame) {
    if (!_server.isClosed) sent.add(frame);
  }

  @override
  Future<void> close([int code = 1000]) async {
    closedByClient = true;
    _closeCode ??= code;
    if (!_server.isClosed) unawaited(_server.close());
  }

  void push(Object frame) {
    if (!_server.isClosed) _server.add(frame is String ? frame : jsonEncode(frame));
  }

  void serverClose(int code) {
    _closeCode = code;
    if (!_server.isClosed) unawaited(_server.close());
  }

  /// The decoded client frames (`op`, `topic`, ...)
  List<Map<String, Object?>> get ops => [for (final f in sent) (jsonDecode(f) as Map).cast<String, Object?>()];

  List<String> opsOf(String op) => [
        for (final o in ops)
          if (o['op'] == op) '${o['topic']}:${o['instrument_id']}:${o['timeframe']}',
      ];
}

/// The connector: records every attempt (time on [timers] + uri), fails while
/// [failures] > 0 with [error].
final class FakeRealtimeConnector {
  FakeRealtimeConnector({this.timers});

  final FakeRealtimeTimers? timers;
  final List<FakeRealtimeChannel> channels = [];
  final List<Uri> uris = [];
  final List<Duration> attemptsAt = [];
  int failures = 0;
  Object error = const RealtimeConnectException('refused');

  Future<RealtimeChannel> call(Uri uri) async {
    uris.add(uri);
    attemptsAt.add(timers?.now ?? Duration.zero);
    if (failures > 0) {
      failures--;
      throw error;
    }
    final channel = FakeRealtimeChannel(uri);
    channels.add(channel);
    return channel;
  }

  FakeRealtimeChannel get last => channels.last;
}

/// A server candle frame on `candles:<id>:<tf>`.
Map<String, Object?> candleFrame(
  String instrumentId,
  String timeframe,
  DateTime time,
  double close, {
  String type = 'candle',
  double? high,
  double? low,
  double? open,
}) =>
    {
      'type': type,
      'topic': 'candles:$instrumentId:$timeframe',
      'instrument_id': instrumentId,
      'timeframe': timeframe,
      'candle': {
        'time': time.millisecondsSinceEpoch ~/ 1000,
        'open': open ?? close,
        'high': high ?? close,
        'low': low ?? close,
        'close': close,
        'volume': 1,
      },
      'sent_at': time.millisecondsSinceEpoch,
    };
