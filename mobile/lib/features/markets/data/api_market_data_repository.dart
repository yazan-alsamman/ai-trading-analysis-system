import 'dart:async';

import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../models/market_models.dart';
import 'instrument_resolver.dart';
import 'market_data_repository.dart';
import 'market_dtos.dart';

// ═══════════════════════════════════════════════════════════
// ApiMarketDataRepository - أسعار وشموع حقيقية (R4، USE_REAL_API فيها markets)
// ═══════════════════════════════════════════════════════════
//
// - الأدوات الحقيقية بس، من الـ resolver (الـ UUID من الخادم، ولا مرة بالكود).
//   الـ hybrid بيبعت لهون الأدوات الحقيقية بس.
// - `GET /market/instruments/{id}/candles?timeframe=&limit=` → `CandleSeries`
//   (تصاعدي، `time` = ثواني unix UTC لبداية الشمعة).
// - السعر: ما في endpoint أسعار → آخر 25 شمعة ساعة ([quoteFromHourlyCandles]):
//   السعر = آخر إغلاق، والتغيّر = مقابل إغلاق قبل 24 ساعة. نفس الطلب بيغذّي
//   الـ sparkline (طلب واحد مش اتنين: [CandleRequests]).
// - ما في polling ولا مؤقّتات (R4): طلب لما تنفتح الشاشة أو بالسحب للتحديث بس.
//   التحديث الحي = WebSocket بـ R5.

/// كم شمعة ساعة للسعر والتغيّر والـ sparkline (24 ساعة + الحالية)
const int kQuoteHourlyCandles = 25;

/// آخر شمعة ساعة انتهت من أكتر من هيك وقت القراءة → السوق مسكّر (ويكند،
/// عطلة، أو الاستراحة اليومية)، والسعر آخر سعر قبل الإغلاق
const Duration kMarketClosedAfter = Duration(minutes: 30);

/// السعر والتغيّر 24س من شموع ساعة تصاعدية (null = ما في شموع).
///
/// - السعر = إغلاق آخر شمعة.
/// - المرجع = إغلاق أحدث شمعة وقتها ≤ وقت الأخيرة − 24 ساعة (بعد الويكند =
///   إغلاق الجمعة). ما في شمعة قديمة كفاية = تغيّر غير معروف (0%، متل [QuoteDto]).
/// - الوقت = نهاية آخر شمعة، أو [now] إذا لسّا مفتوحة. انتهت من أكتر من
///   [kMarketClosedAfter] → [Quote.closed].
Quote? quoteFromHourlyCandles(String symbol, List<Candle> hourly, {required DateTime now}) {
  if (hourly.isEmpty) return null;
  final last = hourly.last;
  final cutoff = last.time.subtract(const Duration(hours: 24));
  Candle? reference;
  for (final c in hourly) {
    if (c.time.isAfter(cutoff)) break;
    reference = c;
  }
  final end = last.time.add(Timeframe.h1.duration).toUtc();
  final at = now.toUtc();
  return Quote(
    symbol: symbol,
    price: last.close,
    reference: reference?.close ?? last.close,
    time: end.isAfter(at) ? at : end,
    closed: at.difference(end) > kMarketClosedAfter,
  );
}

/// طلبات الشموع الحقيقية (R4، حدّ 60 طلب بالدقيقة):
/// - نفس الطلب وهو شغّال (أداة + إطار + عدد) = طلب واحد للكل.
/// - نتيجة (أداة، إطار) بتنعاد استخدامها لمدة [reuseFor] لأي عدد أصغر أو مساوي
///   (السعر والـ sparkline = نفس الـ 25 شمعة ساعة).
/// - 429: ولا طلب لحد ما يخلص `Retry-After` (نفس الخطأ بيرجع فورًا).
/// - [expire] (السحب للتحديث): النتائج القديمة بتنرمى (الانتظار بعد 429 بيضل).
class CandleRequests {
  CandleRequests({DateTime Function()? now, this.reuseFor = const Duration(seconds: 60)}) : _now = now ?? DateTime.now;

  final DateTime Function() _now;
  final Duration reuseFor;

  final Map<String, Future<List<Candle>>> _inFlight = {};
  final Map<String, ({DateTime at, int limit, List<Candle> candles})> _results = {};
  ApiException? _rateLimited;
  DateTime? _blockedUntil;

  /// كم طلب انبعت فعلًا (الاختبارات)
  @visibleForTesting
  int sent = 0;

  /// وقت انتهاء انتظار الـ 429 (null = ما في)
  DateTime? get blockedUntil => _blockedUntil;

  Future<List<Candle>> get(String instrumentId, Timeframe timeframe, int limit, Future<List<Candle>> Function() fetch) {
    final series = '$instrumentId|${timeframe.apiValue}';
    final now = _now();
    final kept = _results[series];
    if (kept != null && kept.limit >= limit && now.difference(kept.at) < reuseFor) {
      final c = kept.candles;
      return Future.value(c.length <= limit ? c : c.sublist(c.length - limit));
    }
    final blocked = _blockedUntil;
    if (blocked != null && now.isBefore(blocked)) return Future.error(_rateLimited!);
    final key = '$series|$limit';
    return _inFlight[key] ??= _send(series, key, limit, fetch);
  }

  Future<List<Candle>> _send(String series, String key, int limit, Future<List<Candle>> Function() fetch) async {
    try {
      sent++;
      final candles = await Future.sync(fetch);
      final kept = _results[series];
      // نتيجة أصغر ما بتمسح نتيجة أكبر جديدة لنفس السلسلة
      if (kept == null || kept.limit <= limit || _now().difference(kept.at) >= reuseFor) {
        _results[series] = (at: _now(), limit: limit, candles: candles);
      }
      return candles;
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.rateLimited) {
        _rateLimited = e;
        _blockedUntil = e.resetAt ?? _now().add(e.retryAfter ?? const Duration(seconds: 30));
      }
      rethrow;
    } finally {
      _inFlight.remove(key);
    }
  }

  void expire() => _results.clear();
}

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

/// الأدوات الحقيقية بس (الـ hybrid بيوجّه لهون حسب [ResolvedInstrument.isReal]).
class ApiMarketDataRepository implements MarketDataRepository {
  ApiMarketDataRepository(this._client, {required this.resolver, CandleRequests? requests, DateTime Function()? now})
      : _now = now ?? DateTime.now,
        requests = requests ?? CandleRequests(now: now);

  final ApiClient _client;

  /// نفس حلّ الأدوات تبع الواجهة (الـ UUID والدقة من الخادم)
  final InstrumentResolver resolver;
  final CandleRequests requests;
  final DateTime Function() _now;

  @override
  bool get isSimulated => false;

  Future<Map<String, ResolvedInstrument>> _real() async => {
        for (final r in await resolver.resolve())
          if (r.isReal) r.symbol: r,
      };

  @override
  Future<List<Instrument>> instruments() async => [for (final r in (await _real()).values) r.toInstrument()];

  @override
  Future<List<Candle>> candles(String symbol, Timeframe timeframe, {int limit = 300}) async {
    final instrument = (await _real())[symbol.trim().toUpperCase()];
    final id = instrument?.id;
    if (id == null) {
      throw ApiException(ApiErrorKind.notFound, statusCode: 404, message: '$symbol is not a real instrument');
    }
    final count = limit.clamp(1, 5000);
    return requests.get(
      id,
      timeframe,
      count,
      () => _client.get<List<Candle>>(
        '/market/instruments/$id/candles',
        query: {'timeframe': timeframe.apiValue, 'limit': count},
        decode: (raw) => candlesFromJson(Json.from(raw) ?? const Json({})),
      ),
    );
  }

  /// سعر كل أداة حقيقية من آخر 25 شمعة ساعة. طلب فاشل = الكل فاشل (الكاش
  /// فوق بيرجّع آخر نسخة محفوظة، "Stale")
  @override
  Future<List<Quote>> quotes() async {
    final symbols = (await _real()).keys;
    final quotes = await Future.wait([
      for (final s in symbols)
        candles(s, Timeframe.h1, limit: kQuoteHourlyCandles).then((c) => quoteFromHourlyCandles(s, c, now: _now())),
    ]);
    return [for (final q in quotes) if (q != null) q];
  }

  /// R4: ما في تحديث حي (ولا polling) - الـ WebSocket بـ R5
  @override
  Stream<List<Quote>> ticks() => const Stream.empty();
}
