import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/data/network_status.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_providers.dart';
import '../../risk/models/position_size.dart';
import '../models/instrument_catalog.dart';
import '../models/market_models.dart';
import '../models/market_session.dart';
import 'market_dtos.dart';

// ═══════════════════════════════════════════════════════════
// InstrumentResolver (I1, R4; G1 2026-12-13: gold only, always real).
//
// - The instrument = the catalog entry (gold) that `GET /market/instruments`
//   lists active, forex/commodity, from [kRealInstrumentSource]. The id (UUID)
//   and precision come from the server: the app never hard-codes a UUID.
// - Not listed → no instrument (screens show a calm "not available" state);
//   offline / server error → an error (cached prices still show, retried when
//   the connection comes back or on pull-to-refresh).
// - UI code keeps symbols; ids only leave through [ResolvedInstrument.id] for
//   the repositories.
// ═══════════════════════════════════════════════════════════

/// The server data source the app accepts (two rows for one symbol → this one
/// wins; any other source alone is ignored).
const String kRealInstrumentSource = 'fxpro';

/// The server instrument the app uses.
@immutable
final class ResolvedInstrument {
  const ResolvedInstrument({
    required this.symbol,
    required this.id,
    required this.precision,
    this.sessionCalendar,
    this.spec,
  });

  final String symbol;

  /// Server UUID.
  final String id;
  final int precision;

  /// R7a3: the server's `session_calendar` (null = missing / unusable → the
  /// local rule, `localSessionCalendar`)
  final SessionCalendar? sessionCalendar;

  /// R9: contract specs (lots, tick, cost) for the on-device size estimate;
  /// null = the server sends none (no estimate on the device)
  final ContractSpec? spec;

  /// Domain instrument for the lists (kind from the catalog).
  Instrument toInstrument() => Instrument(
        id: id,
        symbol: symbol,
        kind: catalogInstrument(symbol)?.kind ?? MarketKind.commodity,
        precision: precision,
      );

  @override
  bool operator ==(Object other) =>
      other is ResolvedInstrument &&
      other.symbol == symbol &&
      other.id == id &&
      other.precision == precision &&
      other.sessionCalendar == sessionCalendar &&
      other.spec == spec;

  @override
  int get hashCode => Object.hash(symbol, id, precision, sessionCalendar, spec);

  @override
  String toString() => 'ResolvedInstrument($symbol, $id, $precision)';
}

/// Resolves the catalog against the server. Throws when the server cannot be
/// read; an empty list = the server lists no active gold.
abstract interface class InstrumentResolver {
  /// The catalog instruments the server lists (gold, or nothing).
  Future<List<ResolvedInstrument>> resolve();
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
      if (bySymbol[entry.symbol] case final row?)
        ResolvedInstrument(
          symbol: entry.symbol,
          id: row.id!.trim(),
          // the server's precision wins over the catalog default
          precision: (row.pricePrecision ?? entry.precision).clamp(0, 8),
          sessionCalendar: SessionCalendar.tryParse(row.sessionCalendar),
          spec: row.spec,
        ),
  ];
}

/// Reads `GET /market/instruments` through [fetch]. A success with gold is kept
/// for the session; a failure is rethrown, and a failure or a list without gold
/// is asked again on the next call.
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

  @override
  Future<List<ResolvedInstrument>> resolve() {
    final cached = _resolved;
    if (cached != null) return cached;
    final future = Future.sync(_fetch).then((rows) {
      final resolved = resolveCatalog(rows);
      if (resolved.isEmpty) _resolved = null;
      return resolved;
    }, onError: (Object error, StackTrace stack) {
      _resolved = null;
      Error.throwWithStackTrace(error, stack);
    });
    return _resolved = future;
  }
}

/// A resolution already started (one per app session): the repositories route
/// by it, so every call of a session sees the SAME answer as the UI
/// ([resolvedInstrumentsProvider]).
final class FixedInstrumentResolver implements InstrumentResolver {
  FixedInstrumentResolver(this._resolved);

  final Future<Map<String, ResolvedInstrument>> _resolved;

  @override
  Future<List<ResolvedInstrument>> resolve() async => (await _resolved).values.toList();
}

/// The resolver the app uses: the server list (`GET /market/instruments`,
/// once per session).
final instrumentResolverProvider = Provider<InstrumentResolver>(
  (ref) => ApiInstrumentResolver.client(ref.watch(apiClientProvider)),
);

/// symbol → server instrument. A failure (offline / server error) is retried
/// when the connection comes back, or on Home pull-to-refresh
/// ([retryInstrumentResolution]).
final resolvedInstrumentsProvider = FutureProvider<Map<String, ResolvedInstrument>>((ref) async {
  try {
    final list = await ref.watch(instrumentResolverProvider).resolve();
    return {for (final r in list) r.symbol: r};
  } catch (_) {
    ref.listen<NetworkStatus>(networkStatusProvider, (previous, next) {
      if (next == NetworkStatus.online) ref.invalidateSelf();
    });
    rethrow;
  }
});

/// Pull-to-refresh / Try again: the last resolution failed (offline / server
/// error) or found no gold → ask the server again. A good resolution is kept
/// for the session.
void retryInstrumentResolution(Ref ref) {
  final current = ref.read(resolvedInstrumentsProvider);
  if (current.hasError || (current.valueOrNull?.isEmpty ?? false)) ref.invalidate(resolvedInstrumentsProvider);
}

/// G1: THE instrument of the app, resolved from `GET /market/instruments`
/// (contract symbol [kGoldSymbol]). Loading while the list is read; data null =
/// the server lists no active gold (calm "not available" state); error = the
/// server could not be read. Screens use this (or [goldSymbolProvider]), never a
/// written symbol or id.
final goldInstrumentProvider = FutureProvider<ResolvedInstrument?>(
  (ref) async => (await ref.watch(resolvedInstrumentsProvider.future)).values.firstOrNull,
);

/// The gold symbol once resolved (null while loading, failed or not listed).
final goldSymbolProvider = Provider<String?>((ref) => ref.watch(goldInstrumentProvider).valueOrNull?.symbol);

/// Symbols the server serves right now (empty while loading / failed / none).
final realSymbolsProvider = Provider<Set<String>>((ref) {
  final resolved = ref.watch(resolvedInstrumentsProvider).valueOrNull ?? const {};
  return resolved.keys.toSet();
});
