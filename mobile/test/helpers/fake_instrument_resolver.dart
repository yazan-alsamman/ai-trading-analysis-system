import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/models/instrument_catalog.dart';

/// Test fake: the catalog entries in [real] resolved (fake server ids); a
/// catalog entry not in [real] is not listed (G1: no simulated fallback).
final class FakeInstrumentResolver implements InstrumentResolver {
  FakeInstrumentResolver({this.real = const {}, this.precision = const {}});

  /// symbol → fake server id
  Map<String, String> real;

  /// symbol → server precision (else the catalog's)
  final Map<String, int> precision;
  int calls = 0;

  @override
  Future<List<ResolvedInstrument>> resolve() async {
    calls++;
    return [
      for (final entry in kInstrumentCatalog)
        if (real[entry.symbol] case final id?)
          ResolvedInstrument(
            symbol: entry.symbol,
            id: id,
            precision: precision[entry.symbol] ?? entry.precision,
          ),
    ];
  }
}
