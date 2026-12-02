import 'dart:async';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../models/market_models.dart';
import 'market_data_repository.dart';
import 'market_dtos.dart';

// ═══════════════════════════════════════════════════════════
// ApiMarketDataRepository - أسعار وشموع حقيقية (USE_REAL_API فيها markets)
// ═══════════════════════════════════════════════════════════
//
// - `GET /market/instruments` → الأدوات (forex + الذهب بس، [InstrumentDto.toDomain]).
// - `GET /market/instruments/{id}/candles?timeframe=&limit=` → `CandleSeries`.
// - السعر: ما في endpoint أسعار. متل الويب: آخر 25 شمعة ساعة → السعر هلّق
//   (آخر إغلاق) والمرجع قبل 24 ساعة (أول إغلاق).
// - التحديث الحي: polling كل [pollInterval] (الـ WebSocket خطوة لاحقة).

/// أدوات المنتج بالخادم: رمز → Instrument (فيه الـ UUID). بينحفظ أول مرة،
/// والفشل بيمسحه حتى المحاولة الجاية تعيد الطلب.
final class InstrumentIndex {
  InstrumentIndex(this._client);

  final ApiClient _client;
  Future<Map<String, Instrument>>? _cache;

  Future<Map<String, Instrument>> load() {
    final cached = _cache;
    if (cached != null) return cached;
    final future = _client.get<Map<String, Instrument>>(
      '/market/instruments',
      query: {'limit': 100, 'is_active': true},
      decode: (raw) {
        final items = Json.from(raw)?.objects('items') ?? const [];
        final list = mapValid(items, (j) => InstrumentDto.fromJson(j).toDomain());
        return {
          for (final i in list)
            if (kProductSymbols.contains(i.symbol) && i.id != null) i.symbol: i,
        };
      },
    );
    _cache = future;
    future.catchError((Object _) {
      _cache = null;
      return const <String, Instrument>{};
    });
    return future;
  }

  /// الأداة بالرمز، أو [ApiException] notFound لو مش موجودة بالخادم
  Future<Instrument> require(String symbol) async {
    final found = (await load())[symbol.toUpperCase()];
    if (found == null) {
      throw ApiException(ApiErrorKind.notFound, statusCode: 404, message: '$symbol is not on the backend');
    }
    return found;
  }
}

class ApiMarketDataRepository implements MarketDataRepository {
  ApiMarketDataRepository(this._client, {InstrumentIndex? index, this.pollInterval = const Duration(seconds: 30)})
      : index = index ?? InstrumentIndex(_client);

  final ApiClient _client;
  final InstrumentIndex index;
  final Duration pollInterval;

  @override
  bool get isSimulated => false;

  @override
  Future<List<Instrument>> instruments() async {
    final bySymbol = await index.load();
    return [
      for (final s in kProductSymbols)
        if (bySymbol[s] case final i?) i,
    ];
  }

  @override
  Future<List<Candle>> candles(String symbol, Timeframe timeframe, {int limit = 300}) async {
    final instrument = await index.require(symbol);
    return _client.get<List<Candle>>(
      '/market/instruments/${instrument.id}/candles',
      query: {'timeframe': timeframe.apiValue, 'limit': limit.clamp(1, 5000)},
      decode: (raw) => candlesFromJson(Json.from(raw) ?? const Json({})),
    );
  }

  /// سعر أداة وحدة من آخر 25 شمعة ساعة (null = ما في شموع)
  Future<Quote?> _quote(String symbol) async {
    final series = await candles(symbol, Timeframe.h1, limit: 25);
    if (series.isEmpty) return null;
    final last = series.last;
    final first = series.first;
    return Quote(
      symbol: symbol,
      price: last.close,
      reference: series.length >= 25 ? first.close : first.open,
      time: last.time,
    );
  }

  @override
  Future<List<Quote>> quotes() async {
    final symbols = (await instruments()).map((i) => i.symbol);
    final results = await Future.wait(symbols.map((s) => _quote(s).then<Quote?>((q) => q, onError: (Object _) => null)));
    return [for (final q in results) if (q != null) q];
  }

  @override
  Stream<List<Quote>> ticks() async* {
    while (true) {
      await Future<void>.delayed(pollInterval);
      try {
        final latest = await quotes();
        if (latest.isNotEmpty) yield latest;
      } on Object {
        // نبضة فاشلة: منستنى الجاية (الكاش بيعرض آخر سعر)
      }
    }
  }
}
