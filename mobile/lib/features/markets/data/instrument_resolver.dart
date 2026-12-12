import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/data/network_status.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_config.dart';
import '../../../core/network/api_providers.dart';
import '../models/instrument_catalog.dart';
import '../models/market_models.dart';
import '../models/market_session.dart';
import 'market_dtos.dart';

// ═══════════════════════════════════════════════════════════
// InstrumentResolver (I1, HANDOFF §6e (a)): catalog symbol → real or simulated.
//
// - Real = the catalog allows it ([CatalogInstrument.realDataAvailable]) AND
//   `GET /market/instruments` lists it active, forex/commodity, from
//   [kRealInstrumentSource]. The id (UUID) and precision come from the server:
//   the app never hard-codes a UUID.
// - Not listed, offline or any failure → simulated for that instrument only.
// - UI code keeps symbols; ids only leave through [ResolvedInstrument.id] for
//   the real repositories.
// ═══════════════════════════════════════════════════════════

/// The server data source the app accepts as real (two rows for one symbol →
/// this one wins; any other source alone stays simulated).
const String kRealInstrumentSource = 'fxpro';

/// How one catalog instrument is served right now.
@immutable
final class ResolvedInstrument {
  const ResolvedInstrument({
    required this.symbol,
    this.id,
    required this.precision,
    required this.isReal,
    this.sessionCalendar,
  }) : assert(!isReal || id != null, 'a real instrument needs its server id');

  /// The catalog's simulated entry (no id, catalog precision).
  factory ResolvedInstrument.simulated(CatalogInstrument entry) =>
      ResolvedInstrument(symbol: entry.symbol, precision: entry.precision, isReal: false);

  final String symbol;

  /// Server UUID - only for a real instrument.
  final String? id;
  final int precision;
  final bool isReal;

  /// R7a3: the server's `session_calendar` (null = missing / unusable → the
  /// local rule, `localSessionCalendar`)
  final SessionCalendar? sessionCalendar;

  InstrumentSource get source => isReal ? InstrumentSource.real : InstrumentSource.simulated;

  /// Domain instrument for the lists (kind from the catalog).
  Instrument toInstrument() => Instrument(
        id: id,
        symbol: symbol,
        kind: catalogInstrument(symbol)?.kind ?? MarketKind.forex,
        precision: precision,
      );

  @override
  bool operator ==(Object other) =>
      other is ResolvedInstrument &&
      other.symbol == symbol &&
      other.id == id &&
      other.precision == precision &&
      other.isReal == isReal &&
      other.sessionCalendar == sessionCalendar;

  @override
  int get hashCode => Object.hash(symbol, id, precision, isReal, sessionCalendar);

  @override
  String toString() => 'ResolvedInstrument($symbol, ${isReal ? 'real $id' : 'simulated'}, $precision)';
}

/// Resolves the whole catalog. Never throws: a failure means simulated.
abstract interface class InstrumentResolver {
  /// One entry per [kInstrumentCatalog] instrument, in catalog order.
  Future<List<ResolvedInstrument>> resolve();
}

/// Everything simulated (the `markets` flag is off, and the test default).
class SimulatedInstrumentResolver implements InstrumentResolver {
  const SimulatedInstrumentResolver();

  @override
  Future<List<ResolvedInstrument>> resolve() async => resolveCatalog(const []);
}

/// Pure resolution of the catalog against the server rows (no network).
List<ResolvedInstrument> resolveCatalog(Iterable<InstrumentDto> serverRows) {
  final bySymbol = <String, InstrumentDto>{};
  for (final row in serverRows) {
    final symbol = row.symbol?.trim().toUpperCase();
    final id = row.id?.trim();
    if (symbol == null || id == null || id.isEmpty) continue;
    if (row.source != kRealInstrumentSource) continue;
    // drops crypto / stock and inactive rows
    if (row.toDomain() == null) continue;
    bySymbol.putIfAbsent(symbol, () => row);
  }
  return [
    for (final entry in kInstrumentCatalog)
      if (entry.realDataAvailable && bySymbol[entry.symbol] != null)
        ResolvedInstrument(
          symbol: entry.symbol,
          id: bySymbol[entry.symbol]!.id!.trim(),
          // the server's precision wins over the catalog default
          precision: (bySymbol[entry.symbol]!.pricePrecision ?? entry.precision).clamp(0, 8),
          isReal: true,
          sessionCalendar: SessionCalendar.tryParse(bySymbol[entry.symbol]!.sessionCalendar),
        )
      else
        ResolvedInstrument.simulated(entry),
  ];
}

/// Reads `GET /market/instruments` through [fetch]. A success is kept for the
/// session; a failure answers "all simulated" and is retried on the next call.
class ApiInstrumentResolver implements InstrumentResolver {
  ApiInstrumentResolver(this._fetch);

  /// `GET /market/instruments?is_active=true&limit=100` → the page items.
  factory ApiInstrumentResolver.client(ApiClient client) => ApiInstrumentResolver(
        () => client.get<List<InstrumentDto>>(
          '/market/instruments',
          query: {'limit': 100, 'is_active': true},
          decode: (raw) => [
            for (final item in Json.from(raw)?.objects('items') ?? const <Json>[]) InstrumentDto.fromJson(item),
          ],
        ),
      );

  final Future<List<InstrumentDto>> Function() _fetch;
  Future<List<ResolvedInstrument>>? _resolved;

  /// The last call fell back to simulated because the server could not be read.
  bool get lastFailed => _lastFailed;
  bool _lastFailed = false;

  @override
  Future<List<ResolvedInstrument>> resolve() {
    final cached = _resolved;
    if (cached != null) return cached;
    final future = Future.sync(_fetch).then((rows) {
      _lastFailed = false;
      return resolveCatalog(rows);
    }, onError: (Object _) {
      _resolved = null;
      _lastFailed = true;
      return resolveCatalog(const []);
    });
    return _resolved = future;
  }
}

/// A resolution already started (one per app session): the market
/// repositories route by it, so every call of a session sees the SAME answer
/// as the UI ([resolvedInstrumentsProvider]) and a number is never half-real.
final class FixedInstrumentResolver implements InstrumentResolver {
  FixedInstrumentResolver(this._resolved);

  final Future<Map<String, ResolvedInstrument>> _resolved;

  @override
  Future<List<ResolvedInstrument>> resolve() async => (await _resolved).values.toList();
}

/// The resolver the app uses (R4): `markets` in USE_REAL_API → the server
/// list (`GET /market/instruments`, once per session); else all simulated
/// (no request).
final instrumentResolverProvider = Provider<InstrumentResolver>(
  (ref) => ref.watch(useRealApiProvider(ApiFeature.markets))
      ? ApiInstrumentResolver.client(ref.watch(apiClientProvider))
      : const SimulatedInstrumentResolver(),
);

/// symbol → how it is served. Built offline or after a failure (all
/// simulated) → tries again when the connection comes back, or on Home
/// pull-to-refresh ([retryInstrumentResolution]).
final resolvedInstrumentsProvider = FutureProvider<Map<String, ResolvedInstrument>>((ref) async {
  final resolver = ref.watch(instrumentResolverProvider);
  final list = await resolver.resolve();
  if (resolver is ApiInstrumentResolver && resolver.lastFailed) {
    ref.listen<NetworkStatus>(networkStatusProvider, (previous, next) {
      if (next == NetworkStatus.online) ref.invalidateSelf();
    });
  }
  return {for (final r in list) r.symbol: r};
});

/// Pull-to-refresh: the last resolution failed (offline / server error) →
/// ask the server again. A good resolution is kept for the session.
void retryInstrumentResolution(Ref ref) {
  final resolver = ref.read(instrumentResolverProvider);
  if (resolver is ApiInstrumentResolver && resolver.lastFailed) ref.invalidate(resolvedInstrumentsProvider);
}

/// The source of [symbol] once KNOWN; null while the server list is still
/// being read (real API on). UI rule: show nothing source-specific while null
/// (no "Simulated" flash on a real instrument, no simulated model read).
final instrumentSourceKnownProvider = Provider.family<InstrumentSource?, String>((ref, symbol) {
  if (ref.watch(instrumentResolverProvider) is SimulatedInstrumentResolver) return InstrumentSource.simulated;
  final resolved = ref.watch(resolvedInstrumentsProvider).valueOrNull;
  if (resolved == null) return null;
  return resolved[symbol.trim().toUpperCase()]?.source ?? InstrumentSource.simulated;
});

/// Per-instrument source tag for the UI (real | simulated). Unknown, loading
/// or failed → simulated: never claim real data that is not proven real.
final instrumentSourceProvider = Provider.family<InstrumentSource, String>(
  (ref, symbol) => ref.watch(instrumentSourceKnownProvider(symbol)) ?? InstrumentSource.simulated,
);

/// May the UI show SIMULATED model output (model read, plan bands, forecast,
/// sizing, alerts...) for [symbol]? Only when it is known to be simulated:
/// a real instrument hides it (R4 hide list), unknown hides it too.
final showsSimulatedOutputProvider = Provider.family<bool, String>(
  (ref, symbol) => ref.watch(instrumentSourceKnownProvider(symbol)) == InstrumentSource.simulated,
);

/// Is the whole catalog's source known (false only while the real list loads)?
final instrumentSourcesKnownProvider = Provider<bool>(
  (ref) =>
      ref.watch(instrumentResolverProvider) is SimulatedInstrumentResolver ||
      ref.watch(resolvedInstrumentsProvider).hasValue,
);

/// Catalog symbols served by the real backend right now (empty = all simulated).
final realSymbolsProvider = Provider<Set<String>>((ref) {
  if (ref.watch(instrumentResolverProvider) is SimulatedInstrumentResolver) return const {};
  final resolved = ref.watch(resolvedInstrumentsProvider).valueOrNull ?? const {};
  return {
    for (final r in resolved.values)
      if (r.isReal) r.symbol,
  };
});
