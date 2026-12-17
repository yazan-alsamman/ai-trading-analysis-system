import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_time.dart';
import '../../markets/models/market_models.dart';

// ═══════════════════════════════════════════════════════════
// R7c: مختبر الاستراتيجيات (USER DECISION 2026-12-13): الخادم بيقرّر، الجهاز
// بيرسم بس. الاستراتيجيات = الـ 6 الجاهزة عالخادم (`libs/strategies`)، الإشارة
// من `POST /strategies/{key}/preview`، والاختبار من `POST /backtests` (بالخلفية
// عالخادم). الجهاز ولا مرة بيحسب إشارة أو اختبار. أسماء الحقول من
// `docs/api/openapi.json` + `docs/backtesting.md` + كود الخادم (الردود غير
// المكتوبة بالـ openapi: VERIFY (f) 29).
// ═══════════════════════════════════════════════════════════

/// مفاتيح الاستراتيجيات الجاهزة (نفس `libs/strategies/.../strategies.py`)
abstract final class StrategyKeys {
  static const maCrossover = 'ma_crossover';
  static const rsiReversal = 'rsi_reversal';
  static const macdCross = 'macd_cross';
  static const bollingerReversion = 'bollinger_reversion';
  static const supertrendFlip = 'supertrend_flip';
  static const donchianBreakout = 'donchian_breakout';

  static const all = [maCrossover, rsiReversal, macdCross, bollingerReversion, supertrendFlip, donchianBreakout];
  static const fallbackDefault = maCrossover;
}

/// R7c2: شكل حقل الإعداد (من وصف الخادم): [toggle] = مفتاح تشغيل مع شرح،
/// [zeroOff] = رقم + "0 بيوقّف هالفلتر" + "Off" جنبه لما يكون 0، [number] = رقم
enum StrategyParamKind { toggle, zeroOff, number }

/// إعداد واحد للاستراتيجية (`Param.to_dict`: name, type int|float, default, min, max, title)
@immutable
final class StrategyParamSpec {
  const StrategyParamSpec({
    required this.name,
    required this.isInteger,
    required this.defaultValue,
    required this.min,
    required this.max,
    this.title = '',
  });

  final String name;
  final bool isInteger;
  final double defaultValue;
  final double min;
  final double max;

  /// عنوان الخادم (إنجليزي بس، (f) 30) - للمفاتيح يلي ما إلها ترجمة عنّا
  final String title;

  /// int من 0 لـ 1 = مفتاح تشغيل (مثلًا `zero_filter`)
  bool get isToggle => isInteger && min == 0 && max == 1;

  /// R7c2: نوع الحقل من وصف الخادم (ولا مرة من الاسم): مفتاح، رقم، أو رقم
  /// "0 = off" (عنوانو بيقول هيك و0 مسموح)
  StrategyParamKind get kind {
    if (isToggle) return StrategyParamKind.toggle;
    if (min <= 0 && max >= 0 && _zeroOff.hasMatch(title)) return StrategyParamKind.zeroOff;
    return StrategyParamKind.number;
  }

  static final RegExp _zeroOff = RegExp(r'\b0\s*=\s*off\b', caseSensitive: false);

  static StrategyParamSpec? fromJson(Json j) {
    final name = j.string('name');
    final type = j.string('type');
    final def = j.number('default'), min = j.number('min'), max = j.number('max');
    if (name == null || def == null || min == null || max == null || min > max) return null;
    if (type != 'int' && type != 'float') return null;
    return StrategyParamSpec(name: name, isInteger: type == 'int', defaultValue: def, min: min, max: max, title: j.string('title') ?? '');
  }

  /// الرقم بدون أصفار زايدة ("9"، "2.5")
  String format(double value) {
    if (isInteger || value == value.roundToDouble()) return value.round().toString();
    return value.toString();
  }

  @override
  bool operator ==(Object other) =>
      other is StrategyParamSpec &&
      other.name == name &&
      other.isInteger == isInteger &&
      other.defaultValue == defaultValue &&
      other.min == min &&
      other.max == max;

  @override
  int get hashCode => Object.hash(name, isInteger, defaultValue, min, max);
}

/// استراتيجية من الكتالوج (`GET /strategies` → `Strategy.to_dict`)
@immutable
final class StrategyInfo {
  const StrategyInfo({
    required this.key,
    required this.params,
    this.title = '',
    this.description = '',
    this.category = '',
  });

  final String key;

  /// نص الخادم (إنجليزي) - الواجهة بتستعمل ترجمتنا للمفاتيح المعروفة
  final String title;
  final String description;
  final String category;
  final List<StrategyParamSpec> params;

  Map<String, double> get defaults => {for (final p in params) p.name: p.defaultValue};

  StrategyParamSpec? param(String name) {
    for (final p in params) {
      if (p.name == name) return p;
    }
    return null;
  }

  static StrategyInfo? fromJson(Json j) {
    final key = j.string('key');
    if (key == null || key.isEmpty) return null;
    return StrategyInfo(
      key: key,
      title: j.string('title') ?? '',
      description: j.string('description') ?? '',
      category: j.string('category') ?? '',
      params: mapValid(j.objects('params'), StrategyParamSpec.fromJson),
    );
  }
}

/// الكتالوج المحلي: نسخة B3 من `libs/strategies` (الأسماء، القيم الافتراضية،
/// الحدود، وعناوين الإعدادات متل الخادم حتى نوع الحقل يطلع نفسه). بينستعمل
/// بس إذا `GET /strategies` فشل أو رجع فاضي. VERIFY: بيضل مطابق للخادم (الخادم بيرفض الإعدادات الغلط بـ 422 على كل حال).
const List<StrategyInfo> kLocalStrategyCatalog = [
  StrategyInfo(key: StrategyKeys.maCrossover, category: 'trend', params: [
    StrategyParamSpec(name: 'fast', isInteger: true, defaultValue: 9, min: 1, max: 500, title: 'Fast EMA'),
    StrategyParamSpec(name: 'slow', isInteger: true, defaultValue: 21, min: 1, max: 500, title: 'Slow EMA'),
    StrategyParamSpec(name: 'adx_min', isInteger: false, defaultValue: 0, min: 0, max: 100, title: 'Minimum ADX (0 = off)'),
  ]),
  StrategyInfo(key: StrategyKeys.rsiReversal, category: 'mean_reversion', params: [
    StrategyParamSpec(name: 'length', isInteger: true, defaultValue: 14, min: 1, max: 500, title: 'RSI length'),
    StrategyParamSpec(name: 'oversold', isInteger: false, defaultValue: 30, min: 1, max: 99, title: 'Oversold level'),
    StrategyParamSpec(name: 'overbought', isInteger: false, defaultValue: 70, min: 1, max: 99, title: 'Overbought level'),
  ]),
  StrategyInfo(key: StrategyKeys.macdCross, category: 'momentum', params: [
    StrategyParamSpec(name: 'fast', isInteger: true, defaultValue: 12, min: 1, max: 500, title: 'Fast EMA'),
    StrategyParamSpec(name: 'slow', isInteger: true, defaultValue: 26, min: 1, max: 500, title: 'Slow EMA'),
    StrategyParamSpec(name: 'signal', isInteger: true, defaultValue: 9, min: 1, max: 500, title: 'Signal EMA'),
    StrategyParamSpec(name: 'zero_filter', isInteger: true, defaultValue: 0, min: 0, max: 1, title: 'Zero-line filter (0 = off, 1 = on)'),
  ]),
  StrategyInfo(key: StrategyKeys.bollingerReversion, category: 'mean_reversion', params: [
    StrategyParamSpec(name: 'length', isInteger: true, defaultValue: 20, min: 1, max: 500, title: 'Length'),
    StrategyParamSpec(name: 'std', isInteger: false, defaultValue: 2, min: 0.1, max: 10, title: 'Standard deviations'),
  ]),
  StrategyInfo(key: StrategyKeys.supertrendFlip, category: 'trend', params: [
    StrategyParamSpec(name: 'length', isInteger: true, defaultValue: 10, min: 1, max: 500, title: 'ATR length'),
    StrategyParamSpec(name: 'multiplier', isInteger: false, defaultValue: 3, min: 0.1, max: 10, title: 'ATR multiplier'),
  ]),
  StrategyInfo(key: StrategyKeys.donchianBreakout, category: 'breakout', params: [
    StrategyParamSpec(name: 'length', isInteger: true, defaultValue: 20, min: 1, max: 500, title: 'Channel length'),
    StrategyParamSpec(name: 'volume_factor', isInteger: false, defaultValue: 0, min: 0, max: 10, title: 'Volume factor (0 = off)'),
  ]),
];

/// الكتالوج المعروض + مصدره (الخادم أو النسخة المحلية)
@immutable
final class StrategyCatalog {
  const StrategyCatalog({required this.strategies, required this.fromServer});

  final List<StrategyInfo> strategies;
  final bool fromServer;

  StrategyInfo? byKey(String? key) {
    for (final s in strategies) {
      if (s.key == key) return s;
    }
    return null;
  }

  StrategyInfo get first => strategies.first;
}

// ── الإعدادات: تحقّق ──────────────────────────────────────────

enum ParamErrorKind { notNumber, notInteger, outOfRange, fastNotBelowSlow, oversoldNotBelowOverbought }

/// قراءة رقم كتبه المستخدم (بيقبل الفاصلة العربية والأرقام العربية)
double? parseParamInput(String raw) {
  const arabic = '٠١٢٣٤٥٦٧٨٩';
  var text = raw.trim().replaceAll('٫', '.').replaceAll(',', '.');
  for (var i = 0; i < arabic.length; i++) {
    text = text.replaceAll(arabic[i], '$i');
  }
  if (text.isEmpty) return null;
  final v = double.tryParse(text);
  return v == null || !v.isFinite ? null : v;
}

/// تحقّق الإعدادات بنفس قواعد الخادم (`Param.validate` + `check`): النوع،
/// الحدود، وقواعد بين الإعدادات (fast < slow، oversold < overbought).
/// النتيجة: خطأ لكل إعداد غلط (فاضي = كلها سليمة).
Map<String, ParamErrorKind> validateStrategyParams(StrategyInfo strategy, Map<String, String> raw) {
  final errors = <String, ParamErrorKind>{};
  final values = <String, double>{};
  for (final spec in strategy.params) {
    final text = raw[spec.name];
    final v = text == null ? spec.defaultValue : parseParamInput(text);
    if (v == null) {
      errors[spec.name] = ParamErrorKind.notNumber;
    } else if (spec.isInteger && v != v.roundToDouble()) {
      errors[spec.name] = ParamErrorKind.notInteger;
    } else if (v < spec.min || v > spec.max) {
      errors[spec.name] = ParamErrorKind.outOfRange;
    } else {
      values[spec.name] = v;
    }
  }
  bool has(String name) => strategy.param(name) != null && values.containsKey(name);
  switch (strategy.key) {
    case StrategyKeys.maCrossover || StrategyKeys.macdCross:
      if (has('fast') && has('slow') && values['fast']! >= values['slow']!) {
        errors['fast'] = ParamErrorKind.fastNotBelowSlow;
      }
    case StrategyKeys.rsiReversal:
      if (has('oversold') && has('overbought') && values['oversold']! >= values['overbought']!) {
        errors['oversold'] = ParamErrorKind.oversoldNotBelowOverbought;
      }
  }
  return errors;
}

/// القيم بالطلب: int للإعدادات الصحيحة، double للباقي (نفس أنواع الخادم)
Map<String, num> requestParams(StrategyInfo strategy, Map<String, double> values) => {
      for (final spec in strategy.params)
        spec.name: spec.isInteger
            ? (values[spec.name] ?? spec.defaultValue).round()
            : (values[spec.name] ?? spec.defaultValue),
    };

// ── الإشارة الحالية (preview) ─────────────────────────────────

enum StrategySide {
  buy,
  sell;

  static StrategySide? fromApi(String? v) => switch (v?.toLowerCase()) {
        'buy' => buy,
        'sell' => sell,
        _ => null,
      };
}

/// إشارة من الـ preview: `{time (unix s), side, strength, price, reason, details}`
@immutable
final class StrategySignal {
  const StrategySignal({required this.time, required this.side, required this.price, this.strength, this.reason});

  final DateTime time;
  final StrategySide side;
  final double price;
  final double? strength;
  final String? reason;

  static StrategySignal? fromJson(Json j) {
    final time = fromUnixSeconds(j.raw['time']);
    final side = StrategySide.fromApi(j.string('side'));
    final price = j.number('price');
    if (time == null || side == null || price == null) return null;
    return StrategySignal(time: time, side: side, price: price, strength: j.number('strength'), reason: j.string('reason'));
  }
}

/// علامة على الرسم: شراء تحت الشمعة / بيع فوقها (من `markers`: time,
/// position belowBar|aboveBar، shape arrowUp|arrowDown)
@immutable
final class ChartSignalMarker {
  const ChartSignalMarker({required this.time, required this.buy});

  final DateTime time;
  final bool buy;

  static ChartSignalMarker? fromJson(Json j) {
    final time = fromUnixSeconds(j.raw['time']);
    if (time == null) return null;
    final shape = j.string('shape'), position = j.string('position');
    final buy = shape == 'arrowUp' || position == 'belowBar';
    final sell = shape == 'arrowDown' || position == 'aboveBar';
    if (buy == sell) return null;
    return ChartSignalMarker(time: time, buy: buy);
  }

  @override
  bool operator ==(Object other) => other is ChartSignalMarker && other.time == time && other.buy == buy;

  @override
  int get hashCode => Object.hash(time, buy);
}

/// رد `POST /strategies/{key}/preview` (ما إلو schema بالـ openapi، VERIFY (f) 29):
/// `signals`, `markers`, `indicators` (خطوط `{name, outputs: {col: [{time, value}]}}`)، `bars`
@immutable
final class StrategyPreview {
  const StrategyPreview({required this.signals, required this.markers, this.lastBarTime, this.bars});

  final List<StrategySignal> signals;
  final List<ChartSignalMarker> markers;

  /// وقت آخر شمعة بالنافذة (من أوقات خطوط المؤشرات) - null إذا ما انبعتت
  final DateTime? lastBarTime;
  final int? bars;

  static StrategyPreview fromJson(Object? raw) {
    final j = Json.from(raw) ?? const Json({});
    final signals = mapValid(j.objects('signals'), StrategySignal.fromJson)..sort((a, b) => a.time.compareTo(b.time));
    DateTime? last;
    for (final line in j.objects('indicators')) {
      final outputs = line.object('outputs');
      if (outputs == null) continue;
      for (final key in outputs.raw.keys) {
        for (final point in outputs.objects(key)) {
          final t = fromUnixSeconds(point.raw['time']);
          if (t != null && (last == null || t.isAfter(last))) last = t;
        }
      }
    }
    return StrategyPreview(
      signals: signals,
      markers: mapValid(j.objects('markers'), ChartSignalMarker.fromJson),
      lastBarTime: last,
      bars: j.integer('bars'),
    );
  }
}

/// ما بيقولو الخادم هلّق: إشارة على آخر شمعة مغلقة ([side])، أو ولا شي (null)
/// مع آخر إشارة بالنافذة ([latest]) إذا في.
@immutable
final class CurrentStrategySignal {
  const CurrentStrategySignal({this.side, this.lastBarTime, this.latest, this.markers = const []});

  factory CurrentStrategySignal.fromPreview(StrategyPreview preview) {
    final latest = preview.signals.lastOrNull;
    final lastBar = preview.lastBarTime ?? latest?.time;
    final onLastBar = latest != null && lastBar != null && !latest.time.isBefore(lastBar);
    return CurrentStrategySignal(
      side: onLastBar ? latest.side : null,
      lastBarTime: lastBar,
      latest: latest,
      markers: preview.markers,
    );
  }

  final StrategySide? side;
  final DateTime? lastBarTime;
  final StrategySignal? latest;
  final List<ChartSignalMarker> markers;

  bool get hasSignal => side != null;
}

/// بداية آخر شمعة مغلقة بـ [timeframe] (الطلب بينتهي عندها: ولا شمعة لسا عم تتشكّل)
DateTime lastClosedCandleStart(DateTime now, Timeframe timeframe) =>
    timeframe.bucketStart(now).subtract(timeframe.duration);

// ── الاختبار ─────────────────────────────────────────────────

/// `BacktestStatus` بالعقد: queued | running | completed | failed | cancelled
enum BacktestStatus {
  queued,
  running,
  completed,
  failed,
  cancelled;

  bool get isActive => this == queued || this == running;

  static BacktestStatus? fromApi(String? v) {
    for (final s in values) {
      if (s.name == v) return s;
    }
    return null;
  }
}

/// فترات الاختبار (أيام قبل هلّق). أطول فترة × 15m ≈ 35 ألف شمعة (< 200 ألف حد الخادم)
enum BacktestRange {
  m1(30),
  m3(90),
  m6(180),
  y1(365);

  const BacktestRange(this.days);

  final int days;

  static BacktestRange? fromDays(int? days) {
    for (final r in values) {
      if (r.days == days) return r;
    }
    return null;
  }

  /// Y2 (جواب صاحب الـ backend 2026-12-13): 1 / 3 / 6 شهور على كل إطار؛ سنة من
  /// 5m وطالع. على 1m السنة ~352 ألف شمعة (الحد 200 ألف) → 422.
  bool availableOn(Timeframe timeframe) => !(this == y1 && timeframe == Timeframe.m1);

  /// الفترة المسموحة على [timeframe]: سنة على 1m → 6 شهور
  BacktestRange fitFor(Timeframe timeframe) => availableOn(timeframe) ? this : m6;
}

/// Y2: بيانات الذهب بتبلّش من هاليوم (جواب صاحب الـ backend 2026-12-13): بداية
/// أي فترة اختبار ما بتكون قبله
final DateTime kGoldDataStartUtc = DateTime.utc(2025, 10, 26);

/// الأطر المتاحة بالمختبر. Y2: 1m انضاف (صاحب الـ backend أكّد إنو 1 / 3 / 6
/// شهور شغّالة عليه؛ السنة لأ → [BacktestRange.availableOn])
const List<Timeframe> kLabTimeframes = [Timeframe.m1, Timeframe.m15, Timeframe.h1, Timeframe.h4, Timeframe.d1];

/// جسم `POST /backtests` (`BacktestCreate`، extra=forbid): الحقول هي بالضبط، بلا `config`
/// (الخادم بيعبّي الافتراضي و`cost_per_unit` تبع الذهب 0.25 لحالو)
@immutable
final class BacktestRequest {
  const BacktestRequest({
    required this.instrumentId,
    required this.timeframe,
    required this.strategyKey,
    required this.params,
    required this.start,
    required this.end,
  });

  /// [now] − [range]؛ النهاية = بداية الدقيقة (مش بالمستقبل). Y2: البداية ما
  /// بتكون قبل [kGoldDataStartUtc] (قبلها ما في بيانات ذهب).
  factory BacktestRequest.forRange({
    required String instrumentId,
    required Timeframe timeframe,
    required String strategyKey,
    required Map<String, num> params,
    required BacktestRange range,
    required DateTime now,
  }) {
    final utc = now.toUtc();
    final end = DateTime.utc(utc.year, utc.month, utc.day, utc.hour, utc.minute);
    return BacktestRequest(
      instrumentId: instrumentId,
      timeframe: timeframe,
      strategyKey: strategyKey,
      params: params,
      start: clampToGoldData(end.subtract(Duration(days: range.days))),
      end: end,
    );
  }

  /// Y2: بداية فترة قبل بيانات الذهب → أول يوم فيه بيانات
  static DateTime clampToGoldData(DateTime start) =>
      start.isBefore(kGoldDataStartUtc) ? kGoldDataStartUtc : start.toUtc();

  final String instrumentId;
  final Timeframe timeframe;
  final String strategyKey;
  final Map<String, num> params;
  final DateTime start;
  final DateTime end;

  Map<String, Object?> toJson() => {
        'instrument_id': instrumentId,
        'timeframe': timeframe.apiValue,
        'strategy_key': strategyKey,
        'params': params,
        'start': toIsoUtc(start),
        'end': toIsoUtc(end),
      };
}

/// أرقام الاختبار يلي بنعرضها (من `metrics` أو `headline`)؛ الناقص = null = مخفي
@immutable
final class BacktestMetrics {
  const BacktestMetrics({
    this.trades,
    this.winRatePct,
    this.totalReturnPct,
    this.averageTrade,
    this.maxDrawdownPct,
    this.profitFactor,
    this.initialCapital,
  });

  final int? trades;
  final double? winRatePct;
  final double? totalReturnPct;

  /// `expectancy` = متوسط صافي الربح لكل صفقة (`metrics.py`: mean(net_pnl))،
  /// بعملة [BacktestRun.moneyCurrency]
  final double? averageTrade;

  /// سالب بالعقد (مثلًا −8.1)
  final double? maxDrawdownPct;
  final double? profitFactor;
  final double? initialCapital;

  bool get isEmpty =>
      trades == null &&
      winRatePct == null &&
      totalReturnPct == null &&
      averageTrade == null &&
      maxDrawdownPct == null &&
      profitFactor == null;

  static BacktestMetrics? fromJson(Json? j) {
    if (j == null) return null;
    final m = BacktestMetrics(
      trades: j.integer('trades'),
      winRatePct: j.number('win_rate_pct'),
      totalReturnPct: j.number('total_return_pct'),
      averageTrade: j.number('expectancy'),
      maxDrawdownPct: j.number('max_drawdown_pct'),
      profitFactor: j.number('profit_factor'),
      initialCapital: j.number('initial_capital'),
    );
    return m.isEmpty ? null : m;
  }
}

/// نقطة منحنى رأس المال (`Point {time (unix s), value}`)
typedef EquityPoint = ({DateTime time, double value});

/// اختبار (`BacktestSummary` بالقائمة، `BacktestRead` بالتفاصيل). حقول التفاصيل
/// (`metrics`, `equity`, `cost_*`) null / فاضية بالملخّص.
@immutable
final class BacktestRun {
  const BacktestRun({
    required this.id,
    required this.status,
    required this.progress,
    required this.strategyKey,
    required this.timeframe,
    required this.params,
    this.start,
    this.end,
    this.error,
    this.metrics,
    this.createdAt,
    this.finishedAt,
    this.costModel,
    this.costPerUnit,
    this.equity = const [],
    this.instrumentSymbol,
    this.moneyInQuote = false,
    this.strategyName,
  });

  final String id;
  final BacktestStatus status;
  final int progress;
  final String strategyKey;
  final Timeframe? timeframe;
  final Map<String, double> params;
  final DateTime? start;
  final DateTime? end;
  final String? error;

  /// `metrics` (التفاصيل) أو `headline` (القائمة، بعد ما يكمل)
  final BacktestMetrics? metrics;
  final DateTime? createdAt;
  final DateTime? finishedAt;

  /// `bps` | `fixed_per_unit`؛ الذهب: fixed_per_unit + `cost_per_unit` 0.25
  final String? costModel;
  final double? costPerUnit;
  final List<EquityPoint> equity;

  /// `instrument.symbol` (مثلًا "XAU/USD")
  final String? instrumentSymbol;

  /// R7c2: المبالغ (الرصيد، الربح، `expectancy`) بعملة التسعير تبع الأداة: صح بس
  /// لما `config` انبعت وما فيه `conversion` (`libs/backtest/config.py`: بلا
  /// conversion كل شي بعملة التسعير؛ الملخّص بالقائمة ما فيه config = مش معروف)
  final bool moneyInQuote;

  /// R7d: اسم استراتيجية المستخدم لحظة الاختبار (`config.strategy.name`، التفاصيل
  /// بس) - بيضل حتى لو انحذفت / تغيّر اسمها
  final String? strategyName;

  /// عملة المبالغ ("USD" للذهب) - null = مش مؤكدة = ما منعرض رقم المبلغ
  String? get moneyCurrency {
    final symbol = instrumentSymbol;
    if (!moneyInQuote || symbol == null || !symbol.contains('/')) return null;
    final quote = symbol.split('/').last.trim();
    return quote.isEmpty ? null : quote;
  }

  static BacktestRun? fromJson(Object? raw) {
    final j = Json.from(raw);
    if (j == null) return null;
    final id = j.string('id');
    final status = BacktestStatus.fromApi(j.string('status'));
    if (id == null || status == null) return null;
    final params = j.object('params');
    final config = j.object('config');
    return BacktestRun(
      id: id,
      status: status,
      progress: (j.integer('progress') ?? 0).clamp(0, 100),
      strategyKey: j.string('strategy_key') ?? '',
      timeframe: Timeframe.fromApi(j.string('timeframe')),
      params: {
        if (params != null)
          for (final k in params.raw.keys)
            if (params.number(k) case final v?) k: v,
      },
      start: fromIsoUtc(j.raw['start']),
      end: fromIsoUtc(j.raw['end']),
      error: j.string('error'),
      metrics: BacktestMetrics.fromJson(j.object('metrics')) ?? BacktestMetrics.fromJson(j.object('headline')),
      createdAt: fromIsoUtc(j.raw['created_at']),
      finishedAt: fromIsoUtc(j.raw['finished_at']),
      costModel: j.string('cost_model'),
      costPerUnit: j.number('cost_per_unit'),
      instrumentSymbol: j.object('instrument')?.string('symbol'),
      moneyInQuote: config != null && config.raw['conversion'] == null,
      strategyName: config?.object('strategy')?.string('name'),
      equity: [
        for (final p in j.objects('equity'))
          if ((fromUnixSeconds(p.raw['time']), p.number('value')) case (final t?, final v?)) (time: t, value: v),
      ],
    );
  }
}

/// رصيد الاختبارات اليومي - VERIFY: العقد ما فيه حقل هيك اليوم؛ بينعرض بس إذا
/// الخادم بعت `quota {remaining, limit}` مع `GET /backtests` (ولا مرة تخمين)
@immutable
final class BacktestQuota {
  const BacktestQuota({required this.remaining, required this.limit});

  final int remaining;
  final int limit;

  static BacktestQuota? fromJson(Json? j) {
    final remaining = j?.integer('remaining'), limit = j?.integer('limit');
    if (remaining == null || limit == null || limit <= 0 || remaining < 0) return null;
    return BacktestQuota(remaining: remaining, limit: limit);
  }
}

/// `GET /backtests` (`Page[BacktestSummary]`)
@immutable
final class BacktestList {
  const BacktestList({required this.items, required this.total, this.quota});

  final List<BacktestRun> items;
  final int total;
  final BacktestQuota? quota;

  static BacktestList fromJson(Object? raw) {
    final j = Json.from(raw) ?? const Json({});
    final items = [
      for (final item in j.objects('items'))
        if (BacktestRun.fromJson(item.raw) case final run?) run,
    ];
    return BacktestList(items: items, total: j.integer('total') ?? items.length, quota: BacktestQuota.fromJson(j.object('quota')));
  }
}

/// صفقة (`TradeRead`)
@immutable
final class BacktestTrade {
  const BacktestTrade({
    required this.number,
    required this.long,
    required this.entryTime,
    required this.entryPrice,
    required this.exitTime,
    required this.exitPrice,
    required this.netPnl,
    this.returnPct,
    this.exitReason,
  });

  final int number;

  /// `side` = long | short
  final bool long;
  final DateTime entryTime;
  final double entryPrice;
  final DateTime exitTime;
  final double exitPrice;
  final double netPnl;
  final double? returnPct;
  final String? exitReason;

  static BacktestTrade? fromJson(Json j) {
    final number = j.integer('number');
    final side = j.string('side');
    final entryTime = fromIsoUtc(j.raw['entry_time']), exitTime = fromIsoUtc(j.raw['exit_time']);
    final entryPrice = j.number('entry_price'), exitPrice = j.number('exit_price'), net = j.number('net_pnl');
    if (number == null || (side != 'long' && side != 'short')) return null;
    if (entryTime == null || exitTime == null || entryPrice == null || exitPrice == null || net == null) return null;
    return BacktestTrade(
      number: number,
      long: side == 'long',
      entryTime: entryTime,
      entryPrice: entryPrice,
      exitTime: exitTime,
      exitPrice: exitPrice,
      netPnl: net,
      returnPct: j.number('return_pct'),
      exitReason: j.string('exit_reason'),
    );
  }
}

/// صفحة صفقات (`Page[TradeRead]`)
@immutable
final class BacktestTradesPage {
  const BacktestTradesPage({required this.items, required this.total});

  final List<BacktestTrade> items;
  final int total;

  static BacktestTradesPage fromJson(Object? raw) {
    final j = Json.from(raw) ?? const Json({});
    final items = mapValid(j.objects('items'), BacktestTrade.fromJson);
    return BacktestTradesPage(items: items, total: j.integer('total') ?? items.length);
  }
}

// ── حدود الخادم (429) ─────────────────────────────────────────

enum BacktestLimitKind { running, daily }

/// حد اختبارات من 429 (`backtest_service.check_quota`، رسالة بلا code):
/// "You already have N backtest(s) queued or running (at most M …" أو
/// "Daily backtest limit reached (N per UTC day …"
@immutable
final class BacktestLimit {
  const BacktestLimit(this.kind, {this.count});

  final BacktestLimitKind kind;

  /// running: الحد (M)؛ daily: الحد اليومي (N) - null إذا ما انقرى من الرسالة
  final int? count;

  static BacktestLimit? of(Object error) {
    if (error is! ApiException || error.kind != ApiErrorKind.rateLimited) return null;
    final message = error.message ?? '';
    if (message.contains('queued or running')) {
      final m = RegExp(r'at most (\d+)').firstMatch(message);
      return BacktestLimit(BacktestLimitKind.running, count: int.tryParse(m?.group(1) ?? ''));
    }
    if (message.toLowerCase().contains('daily backtest limit')) {
      final m = RegExp(r'\((\d+) per UTC day').firstMatch(message);
      return BacktestLimit(BacktestLimitKind.daily, count: int.tryParse(m?.group(1) ?? ''));
    }
    return null;
  }
}

/// الحد اليومي بيرجع 00:00 UTC (رسالة الخادم: "try again after 00:00 UTC")
DateTime nextUtcMidnight(DateTime now) {
  final u = now.toUtc();
  return DateTime.utc(u.year, u.month, u.day).add(const Duration(days: 1));
}
