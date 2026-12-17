import 'dart:async';

import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/realtime_client.dart';
import '../models/market_models.dart';
import 'instrument_resolver.dart';
import 'market_data_repository.dart';
import 'market_dtos.dart';
import 'server_quote.dart';

// ═══════════════════════════════════════════════════════════
// ApiMarketDataRepository - أسعار وشموع حقيقية (R4، USE_REAL_API فيها markets)
// ═══════════════════════════════════════════════════════════
//
// - الأدوات الحقيقية بس، من الـ resolver (الـ UUID من الخادم، ولا مرة بالكود).
//   الـ hybrid بيبعت لهون الأدوات الحقيقية بس.
// - `GET /market/instruments/{id}/candles?timeframe=&limit=` → `CandleSeries`
//   (تصاعدي، `time` = ثواني unix UTC لبداية الشمعة).
// - السعر: Y2 `GET /market/instruments/{id}/quote` (server_quote.dart)؛ خادم
//   قديم → آخر 25 شمعة ساعة ([quoteFromHourlyCandles]): السعر = آخر إغلاق،
//   والتغيّر = مقابل إغلاق قبل 24 ساعة. نفس الطلب بيغذّي الـ sparkline (طلب
//   واحد مش اتنين: [CandleRequests]).
// - ما في polling ولا مؤقّتات (R4): طلب لما تنفتح الشاشة أو بالسحب للتحديث بس.
// - R5: التحديث الحي من الـ WebSocket ([RealtimeClient]، `realtime` بـ USE_REAL_API):
//   السعر = إغلاق شمعة الـ 1m الحالية (`candles:<id>:1m`) والتغيّر = مقابل نفس
//   مرجع الـ 24 ساعة تبع [quotes]؛ الرسم = تدفّق إطاره نفسه ([liveCandles]).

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

  /// R5: فجوة بالشموع الحيّة: نتائج هالإطار بتنرمى حتى التحميل الجاي يوصل للخادم
  void expireTimeframe(Timeframe timeframe) =>
      _results.removeWhere((series, _) => series.endsWith('|${timeframe.apiValue}'));
}

/// R5: شمعة من frame `snapshot` / `candle` تبع topic شموع (null = frame غلط أو
/// `snapshot` فاضي)
Candle? liveCandleFromFrame(Map<String, Object?> frame) {
  final type = frame['type'];
  if (type != 'snapshot' && type != 'candle') return null;
  final json = Json.from(frame['candle']);
  return json == null ? null : CandleDto.fromJson(json).toDomain();
}

/// R5: سعر حي من شمعة [timeframe] الحالية: السعر = إغلاقها، والمرجع = مرجع
/// الـ 24 ساعة الموجود. شمعة خلصت من أكتر من [kMarketClosedAfter] (`snapshot`
/// لسوق مسكّر) = مش سعر حي (null): حالة "Market closed" بتضل.
Quote? quoteFromLiveCandle(
  String symbol,
  Candle candle, {
  required double reference,
  required DateTime now,
  Timeframe timeframe = Timeframe.m1,
}) {
  final end = candle.time.add(timeframe.duration).toUtc();
  final at = now.toUtc();
  if (at.difference(end) > kMarketClosedAfter) return null;
  return Quote(symbol: symbol, price: candle.close, reference: reference, time: end.isAfter(at) ? at : end);
}

/// أداة الخادم (الذهب، G1) من الـ resolver.
class ApiMarketDataRepository implements MarketDataRepository {
  ApiMarketDataRepository(
    this._client, {
    required this.resolver,
    CandleRequests? requests,
    DateTime Function()? now,
    this.realtime,
    this.quoteGate,
  })  : _now = now ?? DateTime.now,
        requests = requests ?? CandleRequests(now: now);

  /// Y2: `GET …/quote` (null = الحساب القديم من الشموع بس)
  final QuoteEndpointGate? quoteGate;

  final ApiClient _client;

  /// نفس حلّ الأدوات تبع الواجهة (الـ UUID والدقة من الخادم)
  final InstrumentResolver resolver;
  final CandleRequests requests;
  final DateTime Function() _now;

  /// R5: الـ WebSocket (null = `realtime` مطفي أو ما في حساب: ولا تحديث حي)
  final RealtimeClient? realtime;

  /// آخر سعر لكل أداة (منه مرجع الـ 24 ساعة للنبضات)
  final Map<String, Quote> _lastQuotes = {};
  bool _loadingReference = false;
  DateTime? _referenceTriedAt;

  Future<Map<String, ResolvedInstrument>> _real() async => {
        for (final r in await resolver.resolve()) r.symbol: r,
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

  /// سعر كل أداة حقيقية. Y2: أولًا `GET /market/instruments/{id}/quote` (السعر
  /// والمرجع والتغيّر والنطاق و`market_closed` من الخادم)؛ خادم قديم (404 / 405)
  /// أو شكل غريب = [QuoteEndpointGate.markUnsupported] + آخر 25 شمعة ساعة (متل
  /// قبل، بلا خطأ)؛ أي فشل تاني بالـ endpoint = الشموع لهالمرة. طلب واحد بنفس
  /// الوقت (القراءات المتزامنة بتشارك نفس الطلب). الشموع فشلت = الكل فاشل (الكاش
  /// فوق بيرجّع آخر نسخة محفوظة، "Stale").
  @override
  Future<List<Quote>> quotes() => _quotesInFlight ??= _loadQuotes().whenComplete(() => _quotesInFlight = null);

  Future<List<Quote>>? _quotesInFlight;

  Future<List<Quote>> _loadQuotes() async {
    final real = await _real();
    final quotes = await Future.wait([
      for (final r in real.values) _quoteOf(r),
    ]);
    final result = [for (final q in quotes) if (q != null) q];
    for (final q in result) {
      _lastQuotes[q.symbol] = q;
    }
    return result;
  }

  Future<Quote?> _quoteOf(ResolvedInstrument instrument) async {
    final s = instrument.symbol;
    final gate = quoteGate;
    final id = instrument.id;
    if (gate != null && !gate.unsupported) {
      try {
        gate.calls++;
        return await _client.get<Quote>(
          '/market/instruments/${Uri.encodeComponent(id)}/quote',
          decode: (raw) => quoteFromServerJson(s, raw, now: _now()),
        );
      } on ApiException catch (e) {
        final status = e.statusCode ?? 0;
        // 404 / 405 = خادم قديم؛ 2xx هون = [quoteFromServerJson] رمى (شكل غريب،
        // ApiClient بيحوّله لـ ApiException(server) برمز الجواب)
        if (status == 404 || status == 405 || (status >= 200 && status < 300)) {
          gate.markUnsupported();
        }
        // غير هيك (شبكة، 5xx، 429): الشموع لهالمرة، والـ endpoint بيضل
      }
    }
    final hourly = await candles(s, Timeframe.h1, limit: kQuoteHourlyCandles);
    return quoteFromHourlyCandles(s, hourly, now: _now());
  }

  /// R5: سعر حي لكل أداة حقيقية من `candles:<id>:1m` (ولا polling). بلا
  /// [realtime] = ولا نبضة (متل R4).
  @override
  Stream<List<Quote>> ticks() {
    final client = realtime;
    if (client == null) return const Stream.empty();
    late final StreamController<List<Quote>> out;
    final subs = <StreamSubscription<Map<String, Object?>>>[];
    var cancelled = false;
    out = StreamController<List<Quote>>(
      onListen: () async {
        final Map<String, ResolvedInstrument> real;
        try {
          real = await _real();
        } catch (e, st) {
          if (!cancelled) out.addError(e, st);
          return;
        }
        if (cancelled) return;
        for (final r in real.values) {
          final id = r.id;
          subs.add(client.topic(RealtimeTopic.candles(id, Timeframe.m1.apiValue)).listen((frame) {
            final quote = _tickQuote(r.symbol, frame);
            if (quote != null && !cancelled) out.add([quote]);
          }));
        }
      },
      onCancel: () async {
        cancelled = true;
        await Future.wait([for (final s in subs) s.cancel()]);
      },
    );
    return out.stream;
  }

  Quote? _tickQuote(String symbol, Map<String, Object?> frame) {
    final candle = liveCandleFromFrame(frame);
    if (candle == null) return null;
    final previous = _lastQuotes[symbol];
    if (previous == null) {
      // ما في مرجع 24 ساعة لسّا: ولا تغيّر مخترع، منجيبه (مرة بالدقيقة على الأكتر)
      _loadReference();
      return null;
    }
    final live = quoteFromLiveCandle(symbol, candle, reference: previous.reference, now: _now());
    if (live == null) return null;
    // Y2: التغيّر من نفس `ref_price` تبع الخادم ((live − ref) / ref)؛ نطاق الـ
    // 24 ساعة بيضل تبع آخر قراءة (وبيتوسّع إذا السعر طلع برّاته)، و
    // `market_closed` ما بينحمل (نبضة حيّة = في تداول؛ القراءة الجاية بتقول)
    final high = previous.high24h;
    final low = previous.low24h;
    final quote = previous.hasRange
        ? Quote(
            symbol: live.symbol,
            price: live.price,
            reference: live.reference,
            time: live.time,
            high24h: live.price > high! ? live.price : high,
            low24h: live.price < low! ? live.price : low,
          )
        : live;
    _lastQuotes[symbol] = quote;
    return quote;
  }

  void _loadReference() {
    final now = _now();
    final tried = _referenceTriedAt;
    if (_loadingReference || (tried != null && now.difference(tried) < const Duration(minutes: 1))) return;
    _loadingReference = true;
    _referenceTriedAt = now;
    unawaited(quotes().then<void>((_) {}, onError: (Object _) {}).whenComplete(() => _loadingReference = false));
  }

  /// R5: الشمعة الحالية لإطار الشاشة من الخادم (`candles:<id>:<tf>`؛ السيرفر
  /// بيبثّ 1m 5m 15m 1h 4h 1d)
  @override
  Stream<Candle> liveCandles(String symbol, Timeframe timeframe) {
    final client = realtime;
    if (client == null) return const Stream.empty();
    return Stream.fromFuture(_real()).asyncExpand((real) {
      final id = real[symbol.trim().toUpperCase()]?.id;
      if (id == null) return const Stream<Candle>.empty();
      return client.topic(RealtimeTopic.candles(id, timeframe.apiValue)).expand((frame) {
        final candle = liveCandleFromFrame(frame);
        return candle == null ? const <Candle>[] : [candle];
      });
    });
  }
}
