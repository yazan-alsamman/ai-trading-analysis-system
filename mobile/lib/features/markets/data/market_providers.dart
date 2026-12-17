import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/shell/shell_tab.dart';
import '../../../core/data/low_data_mode.dart';

import '../../../core/data/app_lifecycle.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/database_providers.dart';
import '../models/market_models.dart';
import 'caching_market_data_repository.dart';
import 'instrument_resolver.dart';
import 'market_cache.dart';
import 'api_market_data_repository.dart';
import 'market_data_repository.dart';
import 'server_quote.dart';
import '../../../core/network/api_providers.dart';
import '../../../core/network/realtime_client.dart';

/// H5a: كاش السوق بـ Drift (مفتاح واحد). شغّال = الأسعار والشموع بتنكتب
/// بالكاش وبترجع منه بدون اتصال أو لما المصدر يفشل. مطفي = المصدر مباشرة.
const bool kMarketOfflineCache = true;

final marketCacheEnabledProvider = Provider<bool>((ref) => kMarketOfflineCache);

/// ساعة الكاش (وقت الكتابة + حدّ كتابة النبضات) - الاختبارات بتثبّتها
final marketCacheClockProvider = Provider<DateTime Function()>((ref) => DateTime.now);

/// كاش الأسعار والشموع (القاعدة بتنفتح أول ما ينكتب/ينقرأ شي)
final marketCacheProvider = Provider<MarketCache>(
  (ref) => MarketCache(ref.watch(appDatabaseProvider), maxCandlesPerSeries: LiveCandlesNotifier.limit),
);

/// المصدر نفسه: الـ API الحقيقي (G1: الذهب بس، ما في محاكاة). الشاشات بتقرأ
/// [marketDataRepositoryProvider]. بيوجّه حسب نفس الحلّ يلي الواجهة بتقراه
/// ([resolvedInstrumentsProvider])؛ حلّ جديد (رجع الاتصال بعد فشل) → repository
/// جديد وكل الأسعار والشموع بتنقرا من جديد.
final marketSourceRepositoryProvider = Provider<MarketDataRepository>(
  (ref) => ApiMarketDataRepository(
    ref.watch(apiClientProvider),
    resolver: FixedInstrumentResolver(ref.watch(resolvedInstrumentsProvider.future)),
    requests: ref.watch(realCandleRequestsProvider),
    // R5: null (ما في حساب) = ولا تحديث حي
    realtime: ref.watch(realtimeClientProvider),
    // Y2: سعر وتغيّر الـ 24 ساعة من الخادم (خادم قديم = الحساب القديم)
    quoteGate: ref.watch(quoteEndpointGateProvider),
  ),
);

/// R4: طلبات الشموع الحقيقية (توحيد الطلبات الشغّالة، إعادة استخدام النتائج،
/// انتظار 429) - وحدة للجلسة، فإعادة بناء الـ repository ما بتعيد الطلبات
final realCandleRequestsProvider = Provider<CandleRequests>((ref) => CandleRequests());

/// يلي بتقرأه الشاشات: المصدر، وفوقه طبقة الكاش (H5a) إذا [kMarketOfflineCache].
final marketDataRepositoryProvider = Provider<MarketDataRepository>(createMarketDataRepository);

/// منطق [marketDataRepositoryProvider] (الاختبارات بترجّعه بعد override السوق الوهمي)
MarketDataRepository createMarketDataRepository(Ref ref) {
  final source = ref.watch(marketSourceRepositoryProvider);
  if (!ref.watch(marketCacheEnabledProvider)) return source;
  final caching = CachingMarketDataRepository(
    source: source,
    cache: ref.watch(marketCacheProvider),
    isOffline: () => ref.read(networkStatusProvider) == NetworkStatus.offline,
    clock: ref.watch(marketCacheClockProvider),
  );
  ref.onDispose(caching.servingCache.dispose);
  return caching;
}

/// آخر قراءة أسعار إجت من الكاش وإحنا متصلين (المصدر فشل) → الشارة "Stale"
final marketServingCacheProvider = Provider<bool>((ref) {
  final repo = ref.watch(marketDataRepositoryProvider);
  if (repo is! CachingMarketDataRepository) return false;
  void changed() => ref.invalidateSelf();
  repo.servingCache.addListener(changed);
  ref.onDispose(() => repo.servingCache.removeListener(changed));
  return repo.servingCache.value;
});

/// H5a: الأسعار المعروضة مش حيّة (بدون اتصال، أو من الكاش لأنو المصدر فشل)
/// → سطر "Last updated" وشارة الحالة. الكاش مطفي = false دايمًا (متل قبل).
final marketShowingSavedProvider = Provider<bool>((ref) {
  if (!ref.watch(marketCacheEnabledProvider)) return false;
  return ref.watch(networkStatusProvider) == NetworkStatus.offline || ref.watch(marketServingCacheProvider);
});

/// Settings → Developer (debug): بيمسح الأسعار والشموع المحفوظة
Future<void> clearMarketCache(WidgetRef ref) async {
  final repo = ref.read(marketDataRepositoryProvider);
  if (repo is CachingMarketDataRepository) await repo.flushWrites();
  await ref.read(marketCacheProvider).clear();
}

/// الأدوات (بترتيب الـ repository)
///
/// H5a (الكاش شغّال): انبنت بدون اتصال (من الكاش أو ما في كاش) → لما يرجع
/// الاتصال بتتحمّل من جديد لحالها.
final instrumentsProvider = FutureProvider<List<Instrument>>((ref) {
  if (ref.read(marketCacheEnabledProvider) && ref.read(networkStatusProvider) == NetworkStatus.offline) {
    ref.listen<NetworkStatus>(networkStatusProvider, (previous, next) {
      if (next == NetworkStatus.online) ref.invalidateSelf();
    });
  }
  return ref.watch(marketDataRepositoryProvider).instruments();
});

final instrumentProvider = Provider.family<Instrument?, String>((ref, symbol) {
  final list = ref.watch(instrumentsProvider).valueOrNull ?? const [];
  for (final i in list) {
    if (i.symbol == symbol) return i;
  }
  return null;
});

/// آخر سعر لكل أداة: لقطة أولى، بعدين نبضات حيّة.
///
/// - بدون اتصال: آخر بيانات بتضل ظاهرة والنبضات بتوقف لحد ما يرجع.
/// - التطبيق بالخلفية: النبضات بتوقف كمان، وبترجع لما يرجع (الشموع بتنحمّل
///   من جديد إذا صار في فجوة - [mergeLiveCandle]).
/// - النبضات بتندمج بالخريطة (أداة ما وصلها تحديث بتحافظ على آخر سعر).
class LiveQuotesNotifier extends AsyncNotifier<Map<String, Quote>> {
  /// الأسعار الحالية من وقت ما كان في اتصال (أو من الكاش)؟ لما يرجع الاتصال
  /// منجيب لقطة جديدة لحالنا بدل ما نستنّى أول نبضة
  bool _stale = false;

  @override
  Future<Map<String, Quote>> build() async {
    final repo = ref.watch(marketDataRepositoryProvider);
    final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;
    final paused = !ref.watch(appActiveProvider);
    // H5b: Low data mode = تحديث واحد كل 5 ثواني (صفر = كل نبضة). التبديل بيعيد
    // الاشتراك بس (الأسعار الحالية بتضل)، فالإطفاء بيرجّع النبضات فورًا.
    final interval = ref.watch(quoteUpdateIntervalProvider);
    final previous = state.valueOrNull;
    var disposed = false;
    ref.onDispose(() => disposed = true);

    // الكاش مطفي: متل قبل H5a بالظبط (ما في لقطة جديدة لما يرجع الاتصال)
    final cacheOn = ref.read(marketCacheEnabledProvider);

    if ((offline || paused) && previous != null) {
      _stale = cacheOn && (_stale || offline);
      return previous;
    }
    final Map<String, Quote> snapshot;
    if (previous == null) {
      snapshot = {for (final q in await repo.quotes()) q.symbol: q};
    } else {
      // رجع الاتصال: لقطة جديدة فوق القديمة (فشل = منضل على القديمة والنبضات بتكمّل)
      snapshot = _stale ? mergeNewerQuotes(previous, await _freshOr(repo, previous)) : previous;
    }
    _stale = cacheOn && offline;
    if (disposed || offline || paused) return snapshot;

    void apply(Iterable<Quote> batch) {
      final current = state.valueOrNull ?? snapshot;
      final merged = mergeNewerQuotes(current, batch);
      if (!identical(merged, current)) state = AsyncData(merged);
    }

    // H5b: بالـ Low data mode النبضات بتتجمّع (آخر سعر لكل أداة) وبتنطبّق مرة
    // بأول نبضة، بعدين مرة كل [interval] على الأكتر
    Map<String, Quote>? pending;
    Timer? window;
    void flush() {
      final batch = pending;
      pending = null;
      if (batch != null) apply(batch.values);
    }

    final sub = repo.ticks().listen(
      (batch) {
        if (batch.isEmpty) return;
        if (interval == Duration.zero) return apply(batch);
        final buffer = pending ??= {};
        for (final q in batch) {
          buffer[q.symbol] = q;
        }
        if (window != null) return;
        flush();
        window = Timer.periodic(interval, (timer) {
          if (pending == null) {
            timer.cancel();
            window = null;
          } else {
            flush();
          }
        });
      },
      // نبضة فاشلة ما بتمسح الأسعار - الحالة بتبيّن بشارة التدفّق
      onError: (Object e, StackTrace st) => ref.read(_tickErrorProvider.notifier).state = true,
    );
    ref.onDispose(() {
      sub.cancel();
      window?.cancel();
    });
    return snapshot;
  }

  static Future<Iterable<Quote>> _freshOr(MarketDataRepository repo, Map<String, Quote> previous) async {
    try {
      return await repo.quotes();
    } catch (_) {
      return previous.values;
    }
  }

  /// سحب للتحديث: لقطة جديدة (بدون مسح القديمة أثناء التحميل). تحديثين
  /// ورا بعض آمنين: سعر أقدم ما بيكتب فوق سعر أحدث.
  Future<void> refresh() async {
    final quotes = await ref.read(marketDataRepositoryProvider).quotes();
    final current = state.valueOrNull ?? const <String, Quote>{};
    state = AsyncData(mergeNewerQuotes(current, quotes));
    ref.read(_tickErrorProvider.notifier).state = false;
  }

  /// Y2: أسعار قراها [quoteAutoRefreshProvider] بالخلفية (resume، كل 5 دقايق):
  /// بتندمج بس (ولا `ref` هون: الـ notifier ممكن يكون ناطر إعادة بناء - الاتصال
  /// أو الخلفية تغيّروا للتو - وقراءة `ref` وقتها ممنوعة). قبل أول لقطة = ولا شي.
  void mergeFresh(Iterable<Quote> quotes) {
    final current = state.valueOrNull;
    if (current == null) return;
    final merged = mergeNewerQuotes(current, quotes);
    if (!identical(merged, current)) state = AsyncData(merged);
  }
}

/// Y2: كل قد إيش منقرا سعر الخادم من جديد والسعر ظاهر
const Duration kQuoteRefreshEvery = Duration(minutes: 5);

/// Y2: تحديث سعر [symbol] (وتغيّر الـ 24 ساعة من الخادم) طول ما شاشة بتعرضه
/// ظاهرة (كرت الذهب بالـ Home وراس Signals بيراقبوه بس مع TickerMode):
/// - كل [kQuoteRefreshEvery] (ولا طلب بلا اتصال أو بالخلفية).
/// - الـ resume: الـ endpoint بيتجرّب من جديد (خادم قديم كان) + قراءة وحدة.
/// - التحميل الأول ورجوع الاتصال: [LiveQuotesNotifier] نفسه.
/// طلب واحد بنفس الوقت: الـ repository بيشارك الطلب الشغّال.
final quoteAutoRefreshProvider = Provider.autoDispose.family<void, String>((ref, symbol) {
  var disposed = false;
  // بلا اتصال ولا طلب (R7c3)؛ الفشل ما بيبيّن شي (الأسعار الحالية بتضل)
  Future<void> pull() async {
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) return;
    try {
      final fresh = await ref.read(marketDataRepositoryProvider).quotes();
      if (!disposed) ref.read(liveQuotesProvider.notifier).mergeFresh(fresh);
    } catch (_) {}
  }

  final timer = Timer.periodic(kQuoteRefreshEvery, (_) {
    if (!ref.read(appActiveProvider)) return;
    unawaited(pull());
  });
  ref.listen<bool>(appActiveProvider, (previous, next) {
    if (previous == false && next) {
      ref.read(quoteEndpointGateProvider).retry();
      unawaited(pull());
    }
  });
  ref.onDispose(() {
    disposed = true;
    timer.cancel();
  });
});

/// بيدمج أسعار جديدة: كل سعر بيحلّ محل القديم بس إذا وقته مش أقدم.
/// بدون أي تغيير → نفس الخريطة (identical) فما في إعادة بناء.
Map<String, Quote> mergeNewerQuotes(Map<String, Quote> current, Iterable<Quote> incoming) {
  Map<String, Quote>? next;
  for (final q in incoming) {
    final old = (next ?? current)[q.symbol];
    if (old != null && (q.time.isBefore(old.time) || q == old)) continue;
    (next ??= {...current})[q.symbol] = q;
  }
  return next ?? current;
}

final liveQuotesProvider = AsyncNotifierProvider<LiveQuotesNotifier, Map<String, Quote>>(LiveQuotesNotifier.new);

final _tickErrorProvider = StateProvider<bool>((ref) => false);

/// وقت آخر سعر وصل (أحدث سعر بالقائمة) - سطر "Last updated" بالـ Home
final latestQuoteTimeProvider = Provider<DateTime?>((ref) {
  final quotes = ref.watch(liveQuotesProvider).valueOrNull;
  if (quotes == null || quotes.isEmpty) return null;
  return quotes.values.map((q) => q.time).reduce((a, b) => a.isAfter(b) ? a : b);
});

/// سعر أداة وحدة - الصف بيعيد بناء نفسه بس لما سعره هو يتغيّر
final quoteProvider = Provider.family<Quote?, String>(
  (ref, symbol) => ref.watch(liveQuotesProvider.select((v) => v.valueOrNull?[symbol])),
);

/// R4: حالة التدفّق لأداة وحدة: متل [feedStatusProvider]، بس أداة حقيقية
/// آخر سعرها من سوق مسكّر ([Quote.closed]: ويكند / عطلة) = "Market closed".
/// R5: أداة حقيقية مع الـ WebSocket: عم يتصل = Connecting، انقطع وعم يرجع =
/// Reconnecting، متصل = Live. السوق المسكّر بيضل "Market closed" لحد أول نبضة
/// حقيقية (هي بتمسح `closed`). المحاكاة متل قبل.
/// R7a3: هاي حالة **الاتصال** بس. ولا شاشة بتعرضها لأداة حقيقية: الشارة
/// هناك = `marketStatusProvider` (market_status.dart: الجلسة + socket + عمر السعر).
final instrumentFeedStatusProvider = Provider.family<FeedStatus, String>((ref, symbol) {
  final status = ref.watch(feedStatusProvider);
  if (status != FeedStatus.live) return status;
  final closed = ref.watch(quoteProvider(symbol).select((q) => q?.closed ?? false));
  if (closed) return FeedStatus.marketClosed;
  return switch (ref.watch(realtimeStateProvider)) {
    RealtimeState.connecting => FeedStatus.connecting,
    RealtimeState.reconnecting => FeedStatus.reconnecting,
    _ => status,
  };
});

/// حالة التدفّق للشارة (Live / Offline / ...)
final feedStatusProvider = Provider<FeedStatus>((ref) {
  if (ref.watch(networkStatusProvider) == NetworkStatus.offline) return FeedStatus.offline;
  // بيانات من الكاش وإحنا متصلين: مش Live أبدًا
  if (ref.watch(marketServingCacheProvider)) return FeedStatus.stale;
  if (ref.watch(_tickErrorProvider)) return FeedStatus.error;
  return ref.watch(liveQuotesProvider).when(
        data: (_) => FeedStatus.live,
        loading: () => FeedStatus.connecting,
        error: (_, __) => FeedStatus.error,
      );
});

/// إغلاقات آخر 24 ساعة (شمعة ساعة) للـ sparkline
final sparklineProvider = FutureProvider.autoDispose.family<List<double>, String>((ref, symbol) async {
  // H5a: انبنى بدون اتصال (من الكاش أو فاضي) → بيتحمّل من جديد لما يرجع الاتصال
  // H5b: بالـ Low data mode بيستنّى لحد ما الـ Home يبيّن
  if (ref.read(marketCacheEnabledProvider) && ref.read(networkStatusProvider) == NetworkStatus.offline) {
    reloadWhenBackOnline(ref, tab: ShellTab.home, needed: () => true, reload: ref.invalidateSelf);
  }
  final candles = await ref.watch(marketDataRepositoryProvider).candles(symbol, Timeframe.h1, limit: 25);
  return [for (final c in candles) c.close];
});

/// شموع أداة + إطار، والسعر الحي بيندمج بآخر شمعة.
///
/// تبديل الإطار بسرعة آمن: كل (أداة، إطار) إلو instance منفصل autoDispose،
/// فنتيجة طلب قديم ما بتكتب فوق الإطار الجديد.
class LiveCandlesNotifier extends AutoDisposeFamilyAsyncNotifier<List<Candle>, (String, Timeframe)> {
  /// أكبر نافذة شموع (العادي، وحدّ الكاش لكل سلسلة)
  static const int limit = 300;

  /// R5: الشمعة يلي عملنا عشانها تحميل (فجوة) - تحميل واحد بس لكل شمعة
  DateTime? _refetchedFor;

  @override
  Future<List<Candle>> build((String, Timeframe) arg) async {
    final (symbol, timeframe) = arg;
    // H5b: نافذة أصغر بالـ Low data mode (التبديل بيعيد التحميل بالنافذة الجديدة)
    final window = ref.watch(candleWindowProvider);
    // H5a (الكاش شغّال): انبنت بدون اتصال (من الكاش) أو فشلت → لما يرجع
    // الاتصال بتتحمّل من جديد لحالها
    if (ref.read(marketCacheEnabledProvider)) {
      final builtOffline = ref.read(networkStatusProvider) == NetworkStatus.offline;
      ref.listen<NetworkStatus>(networkStatusProvider, (previous, next) {
        if (previous == NetworkStatus.offline && next == NetworkStatus.online && (builtOffline || state.hasError)) {
          ref.invalidateSelf();
        }
      });
    }
    // R4: شموع الخادم بس: السعر (من شموع الساعة) ما بيندمج بالرسم.
    // R5: الشمعة الحالية من تدفّق إطار الشاشة نفسه بالـ WebSocket ([mergeLiveCandle])
    final repo = ref.watch(marketDataRepositoryProvider);
    final candles = await repo.candles(symbol, timeframe, limit: window);
    final sub = repo.liveCandles(symbol, timeframe).listen(
      (live) {
        final current = state.valueOrNull;
        if (current == null) return;
        final merged = mergeLiveCandle(current, live, timeframe, maxLength: window);
        if (merged == null) {
          // فجوة (فاتنا شموع: انقطاع / خلفية): تحميل واحد من الخادم لهالشمعة
          if (_refetchedFor != live.time) {
            _refetchedFor = live.time;
            ref.read(realCandleRequestsProvider).expireTimeframe(timeframe);
            ref.invalidateSelf();
            return;
          }
          // بعد التحميل لسّا ناقصة: الشمعة الحقيقية بتنضاف (الفجوة بتبيّن)
          state = AsyncData(appendCandle(current, live, maxLength: window));
        } else if (!identical(merged, current)) {
          state = AsyncData(merged);
        }
      },
      onError: (Object _) {}, // الرسم بيضل على آخر شموع (الشارة بتبيّن الحالة)
    );
    ref.onDispose(sub.cancel);
    return candles;
  }
}

/// H5b: كم شمعة بالرسم بالـ Low data mode
const int kLowDataCandleWindow = 120;

/// نافذة شموع الرسم: [LiveCandlesNotifier.limit] عادةً، أصغر بالـ Low data mode
final candleWindowProvider = Provider<int>(
  (ref) => ref.watch(lowDataModeProvider) ? kLowDataCandleWindow : LiveCandlesNotifier.limit,
);

final liveCandlesProvider = AsyncNotifierProvider.autoDispose
    .family<LiveCandlesNotifier, List<Candle>, (String, Timeframe)>(LiveCandlesNotifier.new);

/// R5: بيدمج شمعة حيّة من الخادم (نفس شكل الـ REST) بالشموع:
/// - نفس `time` آخر شمعة → بتحلّ محلها (الخادم هو المرجع: open / high / low / close)
/// - الشمعة التالية مباشرة → بتنضاف (شمعة حقيقية من الخادم، مش تخمين)
/// - أقدم من آخر شمعة أو بلا تغيير → نفس القائمة (identical)
/// - فجوة أكتر من شمعة → null (لازم تحميل من الخادم)
List<Candle>? mergeLiveCandle(List<Candle> candles, Candle live, Timeframe timeframe, {int maxLength = 300}) {
  if (candles.isEmpty) return [live];
  final last = candles.last;
  if (live.time.isBefore(last.time)) return candles;
  if (live.time == last.time) {
    if (live == last) return candles;
    return [...candles.take(candles.length - 1), live];
  }
  if (live.time != last.time.add(timeframe.duration)) return null;
  return appendCandle(candles, live, maxLength: maxLength);
}

/// بيضيف [next] بالآخر وبيشيل الأقدم إذا تجاوزنا [maxLength]
List<Candle> appendCandle(List<Candle> candles, Candle next, {int maxLength = 300}) {
  final kept = candles.length >= maxLength ? candles.skip(candles.length - maxLength + 1) : candles;
  return [...kept, next];
}
