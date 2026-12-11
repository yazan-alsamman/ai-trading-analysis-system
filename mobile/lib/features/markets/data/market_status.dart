import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/app_lifecycle.dart';
import '../../../core/data/json.dart';
import '../../../core/network/api_config.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/network/realtime_client.dart';
import '../models/instrument_catalog.dart';
import '../models/market_session.dart';
import 'instrument_resolver.dart';
import 'market_providers.dart';

// ═══════════════════════════════════════════════════════════
// R7a3: MarketStatus of a REAL instrument = "is the market open and are
// prices flowing?", never just "is the socket connected?".
//
// - closed: the session is closed (server `session_calendar`, else the local
//   rule) → "Market closed" + when it opens.
// - live: session open AND socket connected AND the last price ≤ 2 min old.
// - delayed: session open but the socket is down or the price is older.
//
// One timer to the next change (session boundary or the price turning
// 2 min old), never a per-second poll; re-evaluated when the app resumes.
// Simulated instruments: null (they keep `instrumentFeedStatusProvider`).
// ═══════════════════════════════════════════════════════════

/// The clock of the market status (tests inject a fixed / moving one).
final marketNowProvider = Provider<DateTime Function()>((ref) => DateTime.now);

/// A price older than this is not "Live" any more.
const Duration kLiveMaxAge = Duration(minutes: 2);

/// The server calendar is asked again at most this often (resume / boundary).
const Duration kSessionCalendarRefreshGap = Duration(minutes: 5);

enum MarketStatusKind { live, delayed, closed }

@immutable
final class MarketStatus {
  const MarketStatus._(this.kind, this.opensAt);

  static const MarketStatus live = MarketStatus._(MarketStatusKind.live, null);
  static const MarketStatus delayed = MarketStatus._(MarketStatusKind.delayed, null);

  /// [opensAt] = the next open (UTC), null when not known.
  const MarketStatus.closed({DateTime? opensAt}) : this._(MarketStatusKind.closed, opensAt);

  final MarketStatusKind kind;
  final DateTime? opensAt;

  bool get isClosed => kind == MarketStatusKind.closed;

  @override
  bool operator ==(Object other) => other is MarketStatus && other.kind == kind && other.opensAt == opensAt;

  @override
  int get hashCode => Object.hash(kind, opensAt);

  @override
  String toString() => 'MarketStatus(${kind.name}${opensAt == null ? '' : ', opens $opensAt'})';
}

/// `GET /market/instruments/{id}` → its `session_calendar` (only with
/// `markets` in USE_REAL_API; null otherwise = never asked).
final sessionCalendarFetcherProvider = Provider<Future<SessionCalendar?> Function(String id)?>((ref) {
  if (!ref.watch(useRealApiProvider(ApiFeature.markets))) return null;
  final client = ref.watch(apiClientProvider);
  return (id) => client.get<SessionCalendar?>(
        '/market/instruments/${Uri.encodeComponent(id)}',
        decode: (raw) => SessionCalendar.tryParse(Json.from(raw)?.raw['session_calendar']),
      );
});

/// The server's calendar for a real [symbol]: from the session's instrument
/// list, asked again on app resume and at each session boundary (at most
/// every [kSessionCalendarRefreshGap]; a failure keeps the last one).
class SessionCalendarNotifier extends FamilyNotifier<SessionCalendar?, String> {
  DateTime? _lastAsked;
  int _generation = 0;
  String? _id;

  @override
  SessionCalendar? build(String symbol) {
    _generation++;
    final resolved = ref.watch(resolvedInstrumentsProvider.select((v) => v.valueOrNull?[symbol]));
    _id = resolved != null && resolved.isReal ? resolved.id : null;
    if (_id == null) return null;
    ref.listen<bool>(appActiveProvider, (previous, next) {
      if (previous == false && next) unawaited(refresh());
    });
    return resolved!.sessionCalendar;
  }

  Future<void> refresh() async {
    final id = _id;
    final fetch = ref.read(sessionCalendarFetcherProvider);
    if (id == null || fetch == null) return;
    final now = ref.read(marketNowProvider)();
    final last = _lastAsked;
    if (last != null && now.difference(last) < kSessionCalendarRefreshGap) return;
    _lastAsked = now;
    final generation = _generation;
    try {
      final calendar = await fetch(id);
      if (generation == _generation) state = calendar;
    } catch (_) {
      // offline / server error: keep the calendar we have
    }
  }
}

final sessionCalendarProvider =
    NotifierProvider.family<SessionCalendarNotifier, SessionCalendar?, String>(SessionCalendarNotifier.new);

/// The session of a REAL [symbol] now (null = not real / not known yet).
/// Rebuilt exactly at the next boundary and when the app resumes.
final marketSessionProvider = Provider.family<MarketSession?, String>((ref, symbol) {
  if (ref.watch(instrumentSourceKnownProvider(symbol)) != InstrumentSource.real) return null;
  ref.watch(appActiveProvider);
  final calendar = ref.watch(sessionCalendarProvider(symbol)) ?? localSessionCalendar(symbol);
  if (calendar == null) return const MarketSession(open: true);
  final now = ref.watch(marketNowProvider)();
  final session = marketSessionAt(calendar, now);
  final next = session.nextChange;
  if (next != null) {
    final timer = Timer(next.difference(now.toUtc()), () {
      unawaited(ref.read(sessionCalendarProvider(symbol).notifier).refresh());
      ref.invalidateSelf();
    });
    ref.onDispose(timer.cancel);
  }
  return session;
});

/// The one MarketStatus of a REAL [symbol] (Market screen, Signals header,
/// Home row). null = simulated or not known yet.
final marketStatusProvider = Provider.family<MarketStatus?, String>((ref, symbol) {
  final session = ref.watch(marketSessionProvider(symbol));
  if (session == null) return null;
  if (!session.open) return MarketStatus.closed(opensAt: session.nextOpen);
  ref.watch(appActiveProvider);
  final connected = ref.watch(realtimeStateProvider) == RealtimeState.connected;
  final last = ref.watch(quoteProvider(symbol).select((q) => q?.time));
  if (!connected || last == null) return MarketStatus.delayed;
  final now = ref.watch(marketNowProvider)();
  final age = now.difference(last);
  if (age > kLiveMaxAge) return MarketStatus.delayed;
  // turns Delayed the moment the price passes 2 min without a new one
  final timer = Timer(kLiveMaxAge - age + const Duration(milliseconds: 1), ref.invalidateSelf);
  ref.onDispose(timer.cancel);
  return MarketStatus.live;
});
