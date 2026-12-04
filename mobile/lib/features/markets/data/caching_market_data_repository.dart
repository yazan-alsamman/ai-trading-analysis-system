import 'dart:async';

import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import '../models/instrument_catalog.dart';
import '../models/market_models.dart';
import 'market_cache.dart';
import 'market_data_repository.dart';
import 'market_dtos.dart';

/// بدون اتصال وما في نسخة محفوظة - الشاشة بتبيّن حالة "غير متصل"
final class MarketOfflineException implements Exception {
  const MarketOfflineException();

  @override
  String toString() => 'MarketOfflineException';
}

/// Decorator فوق أي [MarketDataRepository] (محاكاة أو API): بيكتب الأسعار
/// والشموع بالكاش (Drift) وبيرجّعها لما المصدر يفشل أو ما في اتصال.
///
/// - بدون اتصال: ما منطلب من المصدر أبدًا، الكاش مباشرة (أو
///   [MarketOfflineException] إذا فاضي) - هيك المحاكاة كمان بتوري الـ offline.
/// - المصدر فشل: الكاش؛ إذا فاضي → الخطأ الأصلي.
/// - الكتابة بالخلفية (ما منستناها) وأي خطأ كاش بينبلع: الكاش ما بيوقّف شاشة.
/// - النبضات الحيّة: آخر سعر لكل أداة بيتجمّع وبينكتب دفعة وحدة كل
///   [tickWriteInterval] على الأكتر (مش كتابة لكل نبضة)، والباقي بينكتب لما
///   الاشتراك يتسكّر.
/// - [servingCache]: آخر قراءة أسعار إجت من الكاش؟ (الشارة ما بتقول Live)
/// - R4: كل صف محفوظ مفتاحه فيه المصدر ([MarketCache.key]) حسب [sources]
///   (حلّ الأدوات نفسه تبع الواجهة): المحفوظ من مصدر ما بيرجع إلا لنفس المصدر.
class CachingMarketDataRepository implements MarketDataRepository {
  CachingMarketDataRepository({
    required this.source,
    required this.cache,
    required this.isOffline,
    this.sources,
    DateTime Function()? clock,
    this.tickWriteInterval = const Duration(seconds: 5),
  }) : _clock = clock ?? DateTime.now;

  final MarketDataRepository source;
  final MarketCache cache;
  final bool Function() isOffline;

  /// رمز → مصدره (null = كله محاكاة). رمز مش موجود = محاكاة.
  final Future<Map<String, InstrumentSource>> Function()? sources;
  final DateTime Function() _clock;
  final Duration tickWriteInterval;

  final ValueNotifier<bool> servingCache = ValueNotifier(false);

  /// كتابات لسّا شغّالة (الاختبارات بتستنّاها بـ [flushWrites])
  final Set<Future<void>> _writes = {};

  final Map<String, Quote> _pendingTicks = {};
  DateTime? _lastTickWrite;

  /// كم مرة انكتبت دفعة نبضات (الاختبارات)
  @visibleForTesting
  int tickWrites = 0;

  @override
  bool get isSimulated => source.isSimulated;

  @override
  Future<List<Instrument>> instruments() async {
    if (!isOffline()) {
      try {
        return await source.instruments();
      } catch (error) {
        return _instrumentsFromCache(error);
      }
    }
    return _instrumentsFromCache(const MarketOfflineException());
  }

  @override
  Future<List<Quote>> quotes() async {
    if (!isOffline()) {
      try {
        final quotes = await source.quotes();
        servingCache.value = false;
        final at = _clock();
        _write(() async => cache.saveQuotes(_keyedQuotes(quotes, await _keyer()), at));
        return quotes;
      } catch (error) {
        return _quotesFromCache(error);
      }
    }
    return _quotesFromCache(const MarketOfflineException());
  }

  @override
  Future<List<Candle>> candles(String symbol, Timeframe timeframe, {int limit = 300}) async {
    if (!isOffline()) {
      try {
        final candles = await source.candles(symbol, timeframe, limit: limit);
        final at = _clock();
        _write(() async => cache.saveCandles((await _keyer())(symbol), timeframe, candles, at));
        return candles;
      } catch (error) {
        return _candlesFromCache(symbol, timeframe, limit, error);
      }
    }
    return _candlesFromCache(symbol, timeframe, limit, const MarketOfflineException());
  }

  @override
  Stream<List<Quote>> ticks() {
    late final StreamController<List<Quote>> controller;
    StreamSubscription<List<Quote>>? sub;
    controller = StreamController<List<Quote>>(
      onListen: () {
        sub = source.ticks().listen(
          (batch) {
            if (batch.isNotEmpty) {
              servingCache.value = false;
              _bufferTicks(batch);
            }
            controller.add(batch);
          },
          onError: controller.addError,
          onDone: controller.close,
        );
      },
      onPause: () => sub?.pause(),
      onResume: () => sub?.resume(),
      onCancel: () async {
        await sub?.cancel();
        _flushTicks();
      },
    );
    return controller.stream;
  }

  /// R5: الشموع الحيّة مباشرة من المصدر (الكاش بينكتب لما الشموع تنحمّل)
  @override
  Stream<Candle> liveCandles(String symbol, Timeframe timeframe) => source.liveCandles(symbol, timeframe);

  /// بيستنّى كل الكتابات الحالية (الاختبارات + قبل مسح الكاش)
  Future<void> flushWrites() async {
    _flushTicks();
    while (_writes.isNotEmpty) {
      await Future.wait(_writes.toList());
    }
  }

  // ── داخلي ──────────────────────────────────────────────────

  void _bufferTicks(List<Quote> batch) {
    for (final q in batch) {
      _pendingTicks[q.symbol] = q;
    }
    final now = _clock();
    final last = _lastTickWrite;
    if (last == null || now.difference(last) >= tickWriteInterval) _flushTicks(now);
  }

  void _flushTicks([DateTime? at]) {
    if (_pendingTicks.isEmpty) return;
    final batch = _pendingTicks.values.toList();
    _pendingTicks.clear();
    final now = at ?? _clock();
    _lastTickWrite = now;
    tickWrites++;
    _write(() async => cache.saveQuotes(_keyedQuotes(batch, await _keyer()), now));
  }

  /// رمز → مفتاح الكاش حسب مصدره الحالي
  Future<String Function(String symbol)> _keyer() async {
    final map = await sources?.call() ?? const <String, InstrumentSource>{};
    return (symbol) => MarketCache.key(map[symbol] ?? InstrumentSource.simulated, symbol);
  }

  static List<Quote> _keyedQuotes(Iterable<Quote> quotes, String Function(String) key) => [
        for (final q in quotes) Quote(symbol: key(q.symbol), price: q.price, reference: q.reference, time: q.time),
      ];

  void _write(Future<void> Function() write) {
    late final Future<void> future;
    future = Future(write).catchError((Object error) {
      debugPrint('MarketCache: write failed: $error');
    }).whenComplete(() => _writes.remove(future));
    _writes.add(future);
  }

  Future<T?> _read<T>(Future<T?> Function() read) async {
    try {
      return await read();
    } catch (error) {
      debugPrint('MarketCache: read failed: $error');
      return null;
    }
  }

  /// الأسعار المحفوظة من نفس مصدر كل أداة بس (null = ولا وحدة)
  Future<List<Quote>?> _readOwnQuotes() async {
    final cached = await _read(cache.readQuotes);
    if (cached == null) return null;
    final key = await _keyer();
    final own = [
      for (final q in cached.value)
        if (MarketCache.parseKey(q.symbol) case (_, final symbol) when key(symbol) == q.symbol)
          Quote(symbol: symbol, price: q.price, reference: q.reference, time: q.time),
    ];
    return own.isEmpty ? null : own;
  }

  Future<List<Quote>> _quotesFromCache(Object error) async {
    final own = await _readOwnQuotes();
    if (own == null) throw error;
    servingCache.value = true;
    return own;
  }

  Future<List<Candle>> _candlesFromCache(String symbol, Timeframe timeframe, int limit, Object error) async {
    final key = (await _keyer())(symbol);
    final cached = await _read(() => cache.readCandles(key, timeframe, limit: limit));
    if (cached == null) throw error;
    return cached.value;
  }

  /// الأدوات مش محفوظة بجدول: بدون مصدر منبنيها من أسعار الكاش (نفس
  /// الدقة الافتراضية تبع الـ DTO)، بترتيب المنتج
  Future<List<Instrument>> _instrumentsFromCache(Object error) async {
    final own = await _readOwnQuotes();
    if (own == null) throw error;
    final symbols = {for (final q in own) q.symbol};
    final ordered = [
      ...kProductSymbols.where(symbols.contains),
      ...symbols.where((s) => !kProductSymbols.contains(s)),
    ];
    return mapValid(
      [
        for (final s in ordered)
          {'symbol': s, 'market': s.startsWith('XAU') ? 'commodity' : 'forex', 'is_active': true},
      ],
      (m) => InstrumentDto.fromJson(Json(m)).toDomain(),
    );
  }
}
