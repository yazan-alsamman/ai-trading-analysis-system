import 'package:trading_app/features/markets/data/instrument_resolver.dart';
import 'package:trading_app/features/markets/models/instrument_catalog.dart';

/// Test fake: the catalog with the given symbols real (fake server ids), the
/// rest simulated. [fail] = the server could not be read (all simulated).
final class FakeInstrumentResolver implements InstrumentResolver {
  FakeInstrumentResolver({this.real = const {}, this.precision = const {}});

  /// symbol → fake server id
  final Map<String, String> real;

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
            isReal: true,
          )
        else
          ResolvedInstrument.simulated(entry),
    ];
  }
}
