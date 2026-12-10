import 'package:trading_app/features/markets/data/market_cache.dart';
import 'package:trading_app/features/markets/models/instrument_catalog.dart';
import 'package:trading_app/features/markets/models/market_models.dart';

/// R4: the cache key of a simulated instrument (`sim:EUR/USD`), as
/// `CachingMarketDataRepository` writes it.
String simKey(String symbol) => MarketCache.key(InstrumentSource.simulated, symbol);

/// Quotes stored under their simulated cache keys (test seeds).
List<Quote> simKeyed(Iterable<Quote> quotes) => [
      for (final q in quotes) Quote(symbol: simKey(q.symbol), price: q.price, reference: q.reference, time: q.time),
    ];
