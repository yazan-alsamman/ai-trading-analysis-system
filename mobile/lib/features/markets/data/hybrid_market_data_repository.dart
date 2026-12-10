import 'dart:async';

import '../models/market_models.dart';
import 'instrument_resolver.dart';
import 'market_data_repository.dart';

// ═══════════════════════════════════════════════════════════
// HybridMarketDataRepository (I1, wired in R4, HANDOFF §6e D0 1): routes
// every call per instrument by [ResolvedInstrument.isReal]. A real instrument
// is served only by [real] (`ApiMarketDataRepository`), a simulated one only
// by [simulated]: one number never mixes both. `markets` off → not used (the
// simulated repository alone).
// ═══════════════════════════════════════════════════════════

class HybridMarketDataRepository implements MarketDataRepository {
  /// [real] defaults to [simulated] (tests of the routing only).
  HybridMarketDataRepository({MarketDataRepository? real, required this.simulated, required this.resolver})
      : real = real ?? simulated;

  final MarketDataRepository real;
  final MarketDataRepository simulated;
  final InstrumentResolver resolver;

  /// The lists still hold simulated instruments; the per-instrument tag is
  /// [instrumentSourceProvider].
  @override
  bool get isSimulated => true;

  Future<Map<String, ResolvedInstrument>> _resolve() async => {
        for (final r in await resolver.resolve()) r.symbol: r,
      };

  Set<String> _realSymbols(Map<String, ResolvedInstrument> resolved) => {
        for (final r in resolved.values)
          if (r.isReal) r.symbol,
      };

  @override
  Future<List<Instrument>> instruments() async {
    final resolved = await _resolve();
    final simulatedBySymbol = {for (final i in await simulated.instruments()) i.symbol: i};
    return [
      for (final r in resolved.values)
        if (r.isReal)
          r.toInstrument()
        else if (simulatedBySymbol[r.symbol] case final i?)
          i,
    ];
  }

  @override
  Future<List<Candle>> candles(String symbol, Timeframe timeframe, {int limit = 300}) async {
    final isReal = (await _resolve())[symbol]?.isReal ?? false;
    return (isReal ? real : simulated).candles(symbol, timeframe, limit: limit);
  }

  @override
  Future<List<Quote>> quotes() async {
    final resolved = await _resolve();
    final realSymbols = _realSymbols(resolved);
    // Future.wait (not a record .wait): a failure arrives as the source's own
    // error (ApiException 429, offline...), not wrapped
    final results = await Future.wait([
      realSymbols.isEmpty ? Future.value(const <Quote>[]) : real.quotes(),
      simulated.quotes(),
    ]);
    return _route(results[0], results[1], resolved, realSymbols);
  }

  @override
  Stream<List<Quote>> ticks() {
    late final StreamController<List<Quote>> controller;
    final subscriptions = <StreamSubscription<List<Quote>>>[];
    var cancelled = false;
    controller = StreamController<List<Quote>>(
      onListen: () async {
        final Map<String, ResolvedInstrument> resolved;
        try {
          resolved = await _resolve();
        } catch (e, st) {
          if (!cancelled) controller.addError(e, st);
          return;
        }
        if (cancelled) return;
        final realSymbols = _realSymbols(resolved);
        void forward(Stream<List<Quote>> source, bool fromReal) {
          subscriptions.add(source.listen(
            (batch) {
              final kept = [
                for (final q in batch)
                  if (realSymbols.contains(q.symbol) == fromReal && resolved.containsKey(q.symbol)) q,
              ];
              if (kept.isNotEmpty) controller.add(kept);
            },
            onError: controller.addError,
          ));
        }

        if (realSymbols.isNotEmpty) forward(real.ticks(), true);
        if (realSymbols.length < resolved.length) forward(simulated.ticks(), false);
      },
      onPause: () {
        for (final s in subscriptions) {
          s.pause();
        }
      },
      onResume: () {
        for (final s in subscriptions) {
          s.resume();
        }
      },
      onCancel: () async {
        cancelled = true;
        await Future.wait([for (final s in subscriptions) s.cancel()]);
      },
    );
    return controller.stream;
  }

  /// R5: a real symbol's candles only from [real] (the WebSocket), a simulated
  /// one only from [simulated] (none: its chart merges the simulated ticks).
  @override
  Stream<Candle> liveCandles(String symbol, Timeframe timeframe) =>
      Stream.fromFuture(_resolve()).asyncExpand((resolved) => (resolved[symbol]?.isReal ?? false)
          ? real.liveCandles(symbol, timeframe)
          : simulated.liveCandles(symbol, timeframe));

  /// Catalog order; each symbol only from its own source.
  static List<Quote> _route(
    List<Quote> realQuotes,
    List<Quote> simulatedQuotes,
    Map<String, ResolvedInstrument> resolved,
    Set<String> realSymbols,
  ) {
    final bySymbol = <String, Quote>{
      for (final q in simulatedQuotes)
        if (!realSymbols.contains(q.symbol)) q.symbol: q,
      for (final q in realQuotes)
        if (realSymbols.contains(q.symbol)) q.symbol: q,
    };
    return [
      for (final symbol in resolved.keys)
        if (bySymbol[symbol] case final q?) q,
    ];
  }
}
