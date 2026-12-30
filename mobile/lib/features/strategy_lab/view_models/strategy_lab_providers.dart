import 'dart:async';
import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/app_lifecycle.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/storage/preferences_provider.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../markets/data/market_status.dart';
import '../../markets/models/market_models.dart';
import '../data/strategy_lab_repository.dart';
import '../data/trades_csv_sharer.dart';
import '../models/custom_strategy_models.dart';
import '../models/strategy_lab_models.dart';
import 'custom_strategies_providers.dart';

// ═══════════════════════════════════════════════════════════
// R7c: حالة مختبر الاستراتيجيات. الخادم بيقرّر كل شي (الإشارة، الاختبار،
// النتائج)؛ هون بس: الكتالوج، الاختيار المحفوظ عالجهاز، الكاش القصير للإشارة،
// ومتابعة الاختبار بالخلفية (سؤال مع backoff طول ما الشاشة ظاهرة).
// ═══════════════════════════════════════════════════════════

/// الذهب مش موجود عالخادم (المختبر بيعرض حالة هادية + Try again)
final class GoldUnavailableException implements Exception {
  const GoldUnavailableException();
}

// ── R7c3: الاتصال ────────────────────────────────────────────

/// رجوع الاتصال / رجوع التطبيق للواجهة بيستنى هالمدة قبل ما يسأل الخادم: تقلّب
/// سريع (on / off / on) = طلب واحد بس بالآخر
const Duration kLabRefreshDebounce = Duration(seconds: 2);

/// حالة الاتصال تبع المختبر: [online] = فينا نسأل الخادم؛ [epoch] بيزيد مرة وحدة
/// بعد كل رجوع اتصال / رجوع للتطبيق (بعد [kLabRefreshDebounce]) = "اسأل من جديد"
@immutable
final class LabConnection {
  const LabConnection({required this.online, this.epoch = 0});

  final bool online;
  final int epoch;

  @override
  bool operator ==(Object other) => other is LabConnection && other.online == online && other.epoch == epoch;

  @override
  int get hashCode => Object.hash(online, epoch);
}

/// المصدر: [networkStatusProvider] (نفس شريط "غير متصل") + [appActiveProvider].
/// انقطاع = offline فورًا (الإشارة بتختفي، ولا طلب)؛ رجوع / resume = بعد المهلة
/// online + epoch جديد (طلب واحد لكل شي ظاهر).
class LabConnectionNotifier extends Notifier<LabConnection> {
  Timer? _timer;

  bool get _deviceOnline => ref.read(networkStatusProvider) != NetworkStatus.offline;

  @override
  LabConnection build() {
    ref.onDispose(() => _timer?.cancel());
    ref.listen<NetworkStatus>(networkStatusProvider, (previous, next) {
      if (next == NetworkStatus.offline) {
        _timer?.cancel();
        if (state.online) state = LabConnection(online: false, epoch: state.epoch);
      } else {
        _scheduleRefresh();
      }
    });
    ref.listen<bool>(appActiveProvider, (previous, next) {
      if (next && previous == false && _deviceOnline) _scheduleRefresh();
    });
    return LabConnection(online: _deviceOnline);
  }

  void _scheduleRefresh() {
    _timer?.cancel();
    _timer = Timer(kLabRefreshDebounce, () {
      if (!_deviceOnline) return;
      state = LabConnection(online: true, epoch: state.epoch + 1);
    });
  }
}

final labConnectionProvider = NotifierProvider<LabConnectionNotifier, LabConnection>(LabConnectionNotifier.new);

/// خطأ "بلا اتصال" بدون ما نبعت طلب (نفس نوع خطأ الشبكة الحقيقي)
const ApiException _labOffline = ApiException(ApiErrorKind.network);

bool _labOnline(Ref ref) => ref.read(labConnectionProvider).online;

/// الكتالوج: من الخادم؛ فشل / فاضي / بلا اتصال = النسخة المحلية (B3، VERIFY)
/// حتى الشاشة تضل تشتغل (الإشارة والاختبار بدهن الخادم على كل حال). R7c3: النسخة
/// المحلية بتسأل الخادم مرة وحدة عند رجوع الاتصال / التطبيق؛ نسخة الخادم بتضل.
final strategyCatalogProvider = FutureProvider<StrategyCatalog>((ref) async {
  if (_labOnline(ref)) {
    try {
      final list = await ref.watch(strategyLabRepositoryProvider).catalog();
      final usable = [for (final s in list) if (s.params.isNotEmpty || StrategyKeys.all.contains(s.key)) s];
      if (usable.isNotEmpty) return StrategyCatalog(strategies: usable, fromServer: true);
    } on Object {
      // النسخة المحلية تحت
    }
  }
  ref.listen<int>(labConnectionProvider.select((c) => c.epoch), (_, __) => ref.invalidateSelf());
  return const StrategyCatalog(strategies: kLocalStrategyCatalog, fromServer: false);
});

// ── الاختيار المحفوظ ─────────────────────────────────────────

/// آخر استراتيجية + إعداداتها (يلي تغيّرت عن الافتراضي) + الإطار + الفترة
@immutable
final class StrategyLabSettings {
  const StrategyLabSettings({
    this.strategyKey = StrategyKeys.fallbackDefault,
    this.params = const {},
    this.timeframe = Timeframe.h1,
    this.range = BacktestRange.m3,
  });

  final String strategyKey;
  final Map<String, double> params;
  final Timeframe timeframe;
  final BacktestRange range;

  StrategyLabSettings copyWith({String? strategyKey, Map<String, double>? params, Timeframe? timeframe, BacktestRange? range}) =>
      StrategyLabSettings(
        strategyKey: strategyKey ?? this.strategyKey,
        params: params ?? this.params,
        timeframe: timeframe ?? this.timeframe,
        range: range ?? this.range,
      );

  Map<String, Object?> toJson() => {
        'strategy_key': strategyKey,
        'params': params,
        'timeframe': timeframe.apiValue,
        'range_days': range.days,
      };

  static StrategyLabSettings fromJson(Object? raw) {
    final map = raw is Map ? raw : const {};
    final params = map['params'];
    final tf = Timeframe.fromApi(map['timeframe'] as String?);
    final timeframe = tf != null && kLabTimeframes.contains(tf) ? tf : Timeframe.h1;
    final range = BacktestRange.fromDays(map['range_days'] is int ? map['range_days'] as int : null) ?? BacktestRange.m3;
    return StrategyLabSettings(
      strategyKey: map['strategy_key'] is String ? map['strategy_key'] as String : StrategyKeys.fallbackDefault,
      params: {
        if (params is Map)
          for (final e in params.entries)
            if (e.value is num) '${e.key}': (e.value as num).toDouble(),
      },
      timeframe: timeframe,
      // Y2: سنة محفوظة مع 1m (ما بتصير من الشاشة) = 6 شهور
      range: range.fitFor(timeframe),
    );
  }

  @override
  bool operator ==(Object other) =>
      other is StrategyLabSettings &&
      other.strategyKey == strategyKey &&
      mapEquals(other.params, params) &&
      other.timeframe == timeframe &&
      other.range == range;

  @override
  int get hashCode => Object.hash(strategyKey, Object.hashAllUnordered(params.entries.map((e) => (e.key, e.value))), timeframe, range);
}

/// محفوظ بـ SharedPreferences (مفتاح [kStrategyLabPrefsKey]، لكل حساب)
class StrategyLabSettingsNotifier extends Notifier<StrategyLabSettings> {
  @override
  StrategyLabSettings build() {
    // حساب تاني = الإعدادات بتنقرا من جديد (بتكون انمسحت مع مفاتيح الحساب)
    ref.watch(cacheOwnerProvider);
    try {
      final raw = ref.read(sharedPreferencesProvider).getString(kStrategyLabPrefsKey);
      if (raw != null) return StrategyLabSettings.fromJson(jsonDecode(raw));
    } on Object {
      // قيمة تالفة = الافتراضي
    }
    return const StrategyLabSettings();
  }

  void _set(StrategyLabSettings next) {
    if (next == state) return;
    state = next;
    try {
      ref.read(sharedPreferencesProvider).setString(kStrategyLabPrefsKey, jsonEncode(next.toJson()));
    } on Object {
      // التخزين مش متاح (اختبارات بلا prefs): بالذاكرة بس
    }
  }

  /// استراتيجية تانية = إعداداتها الافتراضية
  void selectStrategy(String key) => _set(state.copyWith(strategyKey: key, params: const {}));

  /// إعدادات سليمة بس (الشاشة بتتحقّق قبل)
  void setParams(Map<String, double> params) => _set(state.copyWith(params: Map.unmodifiable(params)));

  void resetParams() => _set(state.copyWith(params: const {}));

  /// Y2: true = الفترة انغيّرت لتناسب الإطار (سنة → 6 شهور على 1m)، والشاشة بتقول
  bool setTimeframe(Timeframe timeframe) {
    final range = state.range.fitFor(timeframe);
    final adjusted = range != state.range;
    _set(state.copyWith(timeframe: timeframe, range: range));
    return adjusted;
  }

  /// Y2: فترة مش متاحة على الإطار الحالي (سنة على 1m) ما بتنختار
  void setRange(BacktestRange range) {
    if (!range.availableOn(state.timeframe)) return;
    _set(state.copyWith(range: range));
  }
}

final strategyLabSettingsProvider =
    NotifierProvider<StrategyLabSettingsNotifier, StrategyLabSettings>(StrategyLabSettingsNotifier.new);

/// الاستراتيجية المختارة من الكتالوج (مفتاح محفوظ مش موجود = أول وحدة) +
/// إعداداتها الفعلية (الافتراضي + المحفوظ السليم)
@immutable
final class SelectedStrategy {
  const SelectedStrategy({required this.strategy, required this.values, required this.timeframe, required this.range, this.custom});

  final StrategyInfo strategy;
  final Map<String, double> values;
  final Timeframe timeframe;
  final BacktestRange range;

  /// R7d: استراتيجية المستخدم المختارة (بلا إعدادات: `params` = `{}` دايمًا)
  final CustomStrategySummary? custom;

  Map<String, num> get requestParams => strategyRequestParams(strategy, values);

  StrategySignalQuery get signalQuery => StrategySignalQuery(strategy.key, timeframe, requestParams);
}

Map<String, num> strategyRequestParams(StrategyInfo s, Map<String, double> values) => requestParams(s, values);

final selectedStrategyProvider = Provider<AsyncValue<SelectedStrategy>>((ref) {
  final settings = ref.watch(strategyLabSettingsProvider);
  // R7d: `custom:<uuid>` = من قائمة استراتيجياتي (بلا إعدادات). مش موجودة (انحذفت /
  // حذف مأجّل / ما انحمّلت بلا اتصال) = الافتراضي الجاهز، والمحفوظ بيضل (بترجع لما تبيّن)
  if (isCustomStrategyKey(settings.strategyKey)) {
    final mine = ref.watch(myStrategiesProvider);
    final match = ref.watch(myStrategyByKeyProvider(settings.strategyKey));
    if (match != null) {
      return AsyncData(SelectedStrategy(
        strategy: StrategyInfo(key: match.key, title: match.name, params: const []),
        values: const {},
        timeframe: settings.timeframe,
        range: settings.range,
        custom: match,
      ));
    }
    if (mine.isLoading && !mine.hasValue && !mine.hasError) return const AsyncLoading();
  }
  return ref.watch(strategyCatalogProvider).whenData((catalog) {
    final strategy = catalog.byKey(settings.strategyKey) ?? catalog.byKey(StrategyKeys.fallbackDefault) ?? catalog.first;
    final values = strategy.defaults;
    if (strategy.key == settings.strategyKey) {
      final saved = {
        for (final e in settings.params.entries)
          if (strategy.param(e.key) != null) e.key: strategy.param(e.key)!.format(e.value),
      };
      final merged = {for (final p in strategy.params) p.name: saved[p.name] ?? p.format(p.defaultValue)};
      if (validateStrategyParams(strategy, merged).isEmpty) {
        for (final e in settings.params.entries) {
          if (strategy.param(e.key) != null) values[e.key] = e.value;
        }
      }
    }
    return SelectedStrategy(strategy: strategy, values: values, timeframe: settings.timeframe, range: settings.range);
  });
});

// ── الإشارة الحالية ──────────────────────────────────────────

/// مفتاح الإشارة: استراتيجية + إطار + إعدادات (الطلب)
@immutable
final class StrategySignalQuery {
  const StrategySignalQuery(this.strategyKey, this.timeframe, this.params);

  final String strategyKey;
  final Timeframe timeframe;
  final Map<String, num> params;

  @override
  bool operator ==(Object other) =>
      other is StrategySignalQuery && other.strategyKey == strategyKey && other.timeframe == timeframe && mapEquals(other.params, params);

  @override
  int get hashCode => Object.hash(strategyKey, timeframe, Object.hashAllUnordered(params.entries.map((e) => (e.key, e.value))));
}

/// الإشارة بتنحفظ هالمدة (الـ preview كلفته 5 من 60 / دقيقة)
const Duration kSignalCacheFor = Duration(minutes: 5);

/// ما بيقولو الخادم هلّق للاستراتيجية (preview لآخر [kSignalWindow] شمعة
/// مغلقة: النهاية = بداية آخر شمعة مغلقة، فولا شمعة عم تتشكّل).
/// R7c3: انقطاع = خطأ offline فورًا بلا طلب (القيمة القديمة بتنرمى، ما منعرض إشارة
/// قديمة)؛ رجوع الاتصال / التطبيق (epoch) = طلب واحد للي ظاهر.
final strategySignalProvider =
    FutureProvider.autoDispose.family<CurrentStrategySignal, StrategySignalQuery>((ref, query) async {
  if (!ref.watch(labConnectionProvider).online) throw _labOffline;
  final gold = await ref.watch(goldInstrumentProvider.future);
  if (gold == null) throw const GoldUnavailableException();
  final now = ref.read(marketNowProvider)();
  final preview = await ref.watch(strategyLabRepositoryProvider).preview(
        query.strategyKey,
        instrumentId: gold.id,
        timeframe: query.timeframe,
        params: query.params,
        end: lastClosedCandleStart(now, query.timeframe),
      );
  final link = ref.keepAlive();
  final timer = Timer(kSignalCacheFor, link.close);
  ref.onDispose(timer.cancel);
  return CurrentStrategySignal.fromPreview(preview);
});

// ── الاختبارات ───────────────────────────────────────────────

/// الاختبارات السابقة على الذهب (الأحدث أولًا، [kPastBacktestsShown]).
/// R7c3: انقطاع = آخر قائمة بتضل (نتائج محفوظة مش حيّة) وما في طلب؛ ما في قائمة =
/// خطأ offline بلا طلب؛ رجوع الاتصال / التطبيق = سؤال واحد.
final pastBacktestsProvider = FutureProvider.autoDispose<BacktestList>((ref) async {
  ref.watch(cacheOwnerProvider);
  ref.watch(labConnectionProvider.select((c) => c.epoch));
  if (!_labOnline(ref)) throw _labOffline;
  final gold = await ref.watch(goldInstrumentProvider.future);
  if (gold == null) throw const GoldUnavailableException();
  return ref.watch(strategyLabRepositoryProvider).backtests(instrumentId: gold.id);
});

/// MOBILE-14: الاختبارات بوضع المقارنة (نفس القائمة، [kCompareCandidatesShown])
final compareCandidatesProvider = FutureProvider.autoDispose<BacktestList>((ref) async {
  ref.watch(cacheOwnerProvider);
  ref.watch(labConnectionProvider.select((c) => c.epoch));
  if (!_labOnline(ref)) throw _labOffline;
  final gold = await ref.watch(goldInstrumentProvider.future);
  if (gold == null) throw const GoldUnavailableException();
  return ref.watch(strategyLabRepositoryProvider).backtests(instrumentId: gold.id, limit: kCompareCandidatesShown);
});

/// MOBILE-14: المقارنة لمعرّفات مفصولة بفاصلة (بترتيب الاختيار). بلا اتصال = بلا طلب.
final backtestCompareProvider = FutureProvider.autoDispose.family<List<BacktestRun>, String>((ref, ids) {
  ref.watch(cacheOwnerProvider);
  if (!_labOnline(ref)) throw _labOffline;
  return ref.watch(strategyLabRepositoryProvider).compare(ids.split(',').where((id) => id.isNotEmpty).toList());
});

/// MOBILE-14: "تصدير الصفقات (CSV)": تحميل البايتات + المشاركة. بلا اتصال =
/// خطأ offline بلا طلب؛ أخطاء الخادم بترجع [ApiException].
Future<void> exportTradesCsv(WidgetRef ref, String backtestId) async {
  if (!ref.read(labConnectionProvider).online) throw _labOffline;
  final bytes = await ref.read(strategyLabRepositoryProvider).tradesCsv(backtestId);
  await ref.read(tradesCsvSharerProvider).share(fileName: tradesCsvFileName(backtestId), bytes: bytes);
}

/// آخر اختبار مكتمل للاستراتيجية (لكرت تبويب Signals) - null = ما في
final lastCompletedBacktestProvider = Provider.autoDispose.family<BacktestRun?, String>((ref, strategyKey) {
  final items = ref.watch(pastBacktestsProvider).valueOrNull?.items ?? const [];
  for (final run in items) {
    if (run.strategyKey == strategyKey && run.status == BacktestStatus.completed && run.metrics != null) return run;
  }
  return null;
});

/// الاختبار الشغّال من المختبر بهالجلسة (حساب تاني = بيتصفّر)
final activeBacktestIdProvider = StateProvider<String?>((ref) {
  ref.watch(cacheOwnerProvider);
  return null;
});

/// فترات السؤال عن حالة الاختبار (backoff؛ الأخيرة بتتكرّر)
const List<Duration> kBacktestPollDelays = [
  Duration(seconds: 2),
  Duration(seconds: 3),
  Duration(seconds: 5),
  Duration(seconds: 8),
  Duration(seconds: 13),
  Duration(seconds: 20),
];

final backtestPollDelaysProvider = Provider<List<Duration>>((ref) => kBacktestPollDelays);

// ── R7c2: انتظار طويل بالطابور ─────────────────────────────────

/// "queued" أكتر من هيك = "Waiting for the server to start this backtest…"
const Duration kQueueLongAfter = Duration(seconds: 60);

/// "queued" أكتر من هيك = "The server hasn't started it yet" + وقف السؤال
const Duration kQueueGiveUpAfter = Duration(minutes: 5);

/// [none] = عادي؛ [long] = رسالة + Keep waiting / Cancel؛ [keptWaiting] = المستخدم
/// قال Keep waiting (رجع كرت التقدّم)؛ [gaveUp] = وقفنا نسأل (الاختبار بيضل محفوظ)
enum BacktestQueueWait { none, long, keptWaiting, gaveUp }

/// من أي وقت الاختبار "queued" (بساعة الجهاز من أول مرة شفناه هيك: ساعة الخادم
/// ما منقارنها بساعة الجهاز، الفرق بينهن ممكن يكون يوم، R8c) + مين قال Keep waiting.
/// لكل حساب (حساب تاني = بيتصفّر).
final class BacktestQueueClock {
  final Map<String, DateTime> since = {};
  final Set<String> keptWaiting = {};

  /// كم صرلو بالطابور (null = مش queued؛ وبينمسح)
  Duration? waited(String id, BacktestRun run, DateTime now) {
    if (run.status != BacktestStatus.queued) {
      since.remove(id);
      keptWaiting.remove(id);
      return null;
    }
    return now.difference(since.putIfAbsent(id, () => now));
  }

  BacktestQueueWait waitOf(String id, Duration? waited) {
    if (waited == null || waited < kQueueLongAfter) return BacktestQueueWait.none;
    if (waited >= kQueueGiveUpAfter) return BacktestQueueWait.gaveUp;
    return keptWaiting.contains(id) ? BacktestQueueWait.keptWaiting : BacktestQueueWait.long;
  }
}

final backtestQueueClockProvider = Provider<BacktestQueueClock>((ref) {
  ref.watch(cacheOwnerProvider);
  return BacktestQueueClock();
});

/// اختبار واحد (`GET /backtests/{id}`). طول ما في حدا عم يتفرّج (الشاشة ظاهرة)
/// وهو queued / running: سؤال مع backoff. الشاشة بتسكّر / بتختفي = الـ provider
/// بينحذف = السؤال بيوقف؛ بترجع = بيبلّش من جديد بسؤال فوري.
class BacktestJobNotifier extends AutoDisposeFamilyAsyncNotifier<BacktestRun, String> {
  Timer? _timer;
  int _attempt = 0;
  bool _disposed = false;

  StrategyLabRepository get _repo => ref.read(strategyLabRepositoryProvider);

  bool get _online => ref.read(labConnectionProvider).online;

  @override
  Future<BacktestRun> build(String id) async {
    _disposed = false;
    _attempt = 0;
    ref.onDispose(() {
      _disposed = true;
      _timer?.cancel();
    });
    // R7c3: انقطاع = السؤال بيوقف (آخر حالة بتضل)؛ رجوع الاتصال / التطبيق = سؤال
    // فوري واحد وbackoff من الأول، بس إذا لسا شغّال (أو ما عنا حالة)
    ref.listen<LabConnection>(labConnectionProvider, (previous, next) {
      if (!next.online) {
        _timer?.cancel();
      } else if (previous != null && next.epoch != previous.epoch && (state.valueOrNull?.status.isActive ?? true)) {
        ref.invalidateSelf();
      }
    });
    if (!_online) throw _labOffline;
    final run = await ref.watch(strategyLabRepositoryProvider).backtest(id);
    _schedule(run);
    return run;
  }

  /// R7c2: صرلو بالطابور [kQueueGiveUpAfter] = ما عاد نسأل
  bool _gaveUp(BacktestRun run) {
    final waited = ref.read(backtestQueueClockProvider).waited(arg, run, ref.read(marketNowProvider)());
    return waited != null && waited >= kQueueGiveUpAfter;
  }

  void _schedule(BacktestRun run) {
    _timer?.cancel();
    if (_disposed || !_online || !run.status.isActive || _gaveUp(run)) return;
    final delays = ref.read(backtestPollDelaysProvider);
    final delay = delays[math.min(_attempt, delays.length - 1)];
    _attempt++;
    _timer = Timer(delay, _poll);
  }

  Future<void> _poll({bool force = false}) async {
    if (_disposed || !_online) return;
    final before = state.valueOrNull;
    if (!force && before != null && _gaveUp(before)) return;
    try {
      final run = await _repo.backtest(arg);
      if (_disposed) return;
      state = AsyncData(run);
      if (!run.status.isActive && (before?.status.isActive ?? true)) ref.invalidate(pastBacktestsProvider);
      _schedule(run);
    } on Object {
      // فشل سؤال (بلا اتصال مثلًا): آخر حالة بتضل، ومنرجع نسأل بالـ backoff
      if (_disposed || before == null) return;
      _schedule(before);
    }
  }

  /// `DELETE /backtests/{id}` (queued / running = إلغاء) ثم سؤال فوري
  Future<void> cancel() async {
    if (!_online) throw _labOffline;
    await _repo.cancelBacktest(arg);
    if (_disposed) return;
    _attempt = 0;
    _timer?.cancel();
    await _poll(force: true);
  }
}

final backtestJobProvider =
    AsyncNotifierProvider.autoDispose.family<BacktestJobNotifier, BacktestRun, String>(BacktestJobNotifier.new);

/// R7c2: حالة الانتظار بالطابور لاختبار (بتتحدّث لحالها عند 60 ث و5 د). بس
/// الشاشة الظاهرة بتتفرّج عليها (متل [backtestJobProvider]).
class BacktestQueueWaitNotifier extends AutoDisposeFamilyNotifier<BacktestQueueWait, String> {
  Timer? _timer;

  @override
  BacktestQueueWait build(String id) {
    _timer?.cancel();
    ref.onDispose(() => _timer?.cancel());
    final run = ref.watch(backtestJobProvider(id)).valueOrNull;
    if (run == null) return BacktestQueueWait.none;
    final clock = ref.read(backtestQueueClockProvider);
    final waited = clock.waited(id, run, ref.read(marketNowProvider)());
    if (waited != null) {
      final next = waited < kQueueLongAfter
          ? kQueueLongAfter - waited
          : (waited < kQueueGiveUpAfter ? kQueueGiveUpAfter - waited : null);
      if (next != null) _timer = Timer(next, ref.invalidateSelf);
    }
    return clock.waitOf(id, waited);
  }

  /// "Keep waiting": رجوع لكرت التقدّم (حد الـ 5 دقايق بيضل)
  void keepWaiting() {
    ref.read(backtestQueueClockProvider).keptWaiting.add(arg);
    ref.invalidateSelf();
  }
}

final backtestQueueWaitProvider =
    NotifierProvider.autoDispose.family<BacktestQueueWaitNotifier, BacktestQueueWait, String>(BacktestQueueWaitNotifier.new);

/// صفقات اختبار مكتمل: صفحات [kBacktestTradesPage] (طلب وحدة بنفس الوقت)
@immutable
final class BacktestTradesState {
  const BacktestTradesState({required this.items, required this.total, this.loadingMore = false, this.moreFailed = false});

  final List<BacktestTrade> items;
  final int total;
  final bool loadingMore;
  final bool moreFailed;

  bool get hasMore => items.length < total;

  BacktestTradesState copyWith({List<BacktestTrade>? items, int? total, bool? loadingMore, bool? moreFailed}) =>
      BacktestTradesState(
        items: items ?? this.items,
        total: total ?? this.total,
        loadingMore: loadingMore ?? this.loadingMore,
        moreFailed: moreFailed ?? this.moreFailed,
      );
}

class BacktestTradesNotifier extends AutoDisposeFamilyAsyncNotifier<BacktestTradesState, String> {
  @override
  Future<BacktestTradesState> build(String id) async {
    final page = await ref.watch(strategyLabRepositoryProvider).trades(id);
    return BacktestTradesState(items: page.items, total: page.total);
  }

  Future<void> loadMore() async {
    final current = state.valueOrNull;
    if (current == null || current.loadingMore || !current.hasMore) return;
    // R7c3: بلا اتصال = ولا طلب ("Try again" بيضل)
    if (!ref.read(labConnectionProvider).online) {
      state = AsyncData(current.copyWith(moreFailed: true));
      return;
    }
    state = AsyncData(current.copyWith(loadingMore: true, moreFailed: false));
    try {
      final page = await ref.read(strategyLabRepositoryProvider).trades(arg, offset: current.items.length);
      state = AsyncData(current.copyWith(items: [...current.items, ...page.items], total: page.total, loadingMore: false));
    } on Object {
      state = AsyncData(current.copyWith(loadingMore: false, moreFailed: true));
    }
  }
}

final backtestTradesProvider = AsyncNotifierProvider.autoDispose
    .family<BacktestTradesNotifier, BacktestTradesState, String>(BacktestTradesNotifier.new);
