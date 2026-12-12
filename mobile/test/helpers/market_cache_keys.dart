import 'package:trading_app/features/markets/data/market_cache.dart';
import 'package:trading_app/features/markets/models/market_models.dart';

/// The cache key of an instrument (`real:XAU/USD`), as
/// `CachingMarketDataRepository` writes it (G1: every instrument is real).
String cacheKey(String symbol) => MarketCache.key(symbol);

/// A pre-G1 simulated key (`sim:EUR/USD`): left on old devices, never read,
/// deleted once at start (G1 cleanup).
String legacySimKey(String symbol) => '${MarketCache.kLegacySimKeyPrefix}$symbol';

/// Quotes stored under their cache keys (test seeds).
List<Quote> cacheKeyed(Iterable<Quote> quotes) => [
      for (final q in quotes) Quote(symbol: cacheKey(q.symbol), price: q.price, reference: q.reference, time: q.time),
    ];

/// Quotes stored under pre-G1 simulated keys (cleanup seeds).
List<Quote> legacySimKeyed(Iterable<Quote> quotes) => [
      for (final q in quotes) Quote(symbol: legacySimKey(q.symbol), price: q.price, reference: q.reference, time: q.time),
    ];
