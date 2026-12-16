import 'package:flutter/foundation.dart';

import 'market_models.dart';

// ═══════════════════════════════════════════════════════════
// Instrument catalog (I1; G1 2026-12-13: gold only, D8). The ONE place that
// names the product's instrument. The app is real only: the instrument is used
// once `GET /market/instruments` lists it (`InstrumentResolver`); its id and
// precision always come from the server. Screens never write the symbol: they
// read `goldInstrumentProvider` / `goldSymbolProvider`.
// ═══════════════════════════════════════════════════════════

/// The contract's gold symbol (`docs/api/openapi.json`, `InstrumentRead.symbol`).
const String kGoldSymbol = 'XAU/USD';

/// One catalog entry. [precision] is the fallback; the server's
/// `price_precision` wins.
@immutable
final class CatalogInstrument {
  const CatalogInstrument({required this.symbol, required this.kind, required this.precision});

  /// Backend format: `XAU/USD`.
  final String symbol;
  final MarketKind kind;

  /// 2 for gold.
  final int precision;
}

/// The catalog (gold only since G1; no simulated pairs, no crypto).
const List<CatalogInstrument> kInstrumentCatalog = [
  CatalogInstrument(symbol: kGoldSymbol, kind: MarketKind.commodity, precision: 2),
];

/// The catalog entry for [symbol] (case-insensitive), or null if not in the product.
CatalogInstrument? catalogInstrument(String symbol) {
  final s = symbol.trim().toUpperCase();
  for (final c in kInstrumentCatalog) {
    if (c.symbol == s) return c;
  }
  return null;
}
