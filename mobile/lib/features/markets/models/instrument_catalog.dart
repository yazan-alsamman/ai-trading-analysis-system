import 'package:flutter/foundation.dart';

import 'market_models.dart';

// ═══════════════════════════════════════════════════════════
// Instrument catalog (I1, HANDOFF §6e D0 1): the ONE place that lists the
// product's instruments. Hybrid per instrument: an entry is real only when
// [CatalogInstrument.realDataAvailable] is true AND the server lists it
// (`InstrumentResolver`); every other entry runs on the simulation, tagged.
// ═══════════════════════════════════════════════════════════

/// One catalog entry. [precision] is the fallback; a real instrument uses the
/// server's `price_precision`.
@immutable
final class CatalogInstrument {
  const CatalogInstrument({
    required this.symbol,
    required this.kind,
    required this.precision,
    this.realDataAvailable = false,
  });

  /// Backend format: `EUR/USD`, `XAU/USD`.
  final String symbol;
  final MarketKind kind;

  /// 5 for pairs, 3 for JPY, 2 for gold.
  final int precision;

  /// Static switch: may this instrument use the real backend at all? Today
  /// only XAU/USD (the only active server instrument, §6e live facts).
  final bool realDataAvailable;
}

/// The catalog, in display order (forex + gold only, no crypto). The other 4
/// of the old 8 (USD/CHF, AUD/USD, USD/CAD, NZD/USD) are out of the product
/// lists (D0 hide list (g)); their simulated code stays until D0 2 deletes it.
const List<CatalogInstrument> kInstrumentCatalog = [
  CatalogInstrument(symbol: 'EUR/USD', kind: MarketKind.forex, precision: 5),
  CatalogInstrument(symbol: 'XAU/USD', kind: MarketKind.commodity, precision: 2, realDataAvailable: true),
  CatalogInstrument(symbol: 'GBP/USD', kind: MarketKind.forex, precision: 5),
  CatalogInstrument(symbol: 'USD/JPY', kind: MarketKind.forex, precision: 3),
];

/// The catalog entry for [symbol] (case-insensitive), or null if not in the product.
CatalogInstrument? catalogInstrument(String symbol) {
  final s = symbol.trim().toUpperCase();
  for (final c in kInstrumentCatalog) {
    if (c.symbol == s) return c;
  }
  return null;
}

/// Where an instrument's numbers come from. A number is either fully real or
/// fully simulated, never mixed.
enum InstrumentSource { real, simulated }
