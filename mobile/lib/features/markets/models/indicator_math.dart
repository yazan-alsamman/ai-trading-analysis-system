import 'dart:math' as math;

import 'package:flutter/foundation.dart';

import 'market_models.dart';

// ═══════════════════════════════════════════════════════════
// R7c Part A: حساب مؤشرات الرسم بنفس قواعد الخادم بالضبط
// (`libs/indicators/trading_indicators`: core.py, trend.py, momentum.py,
// volatility.py؛ اتفاقيات TA-Lib / TradingView). كل الرسم بياخد مؤشراته من هون
// بس (ولا مؤشر جاهز من Syncfusion). القيمة null = فترة الإحماء (NaN بالخادم).
//
// - SMA: متوسط آخر N، أول قيمة بالشمعة N−1.
// - EMA: α = 2/(N+1)، البذرة = متوسط أول N قيمة صالحة (بالشمعة N−1).
// - RMA (Wilder): نفس الشي بـ α = 1/N.
// - RSI: RMA للربح والخسارة من فرق الإغلاق، أول قيمة بالشمعة N؛ شمعة بلا حركة
//   بتضيف 0 للتنين (بتنقص المتوسطين)، وبلا أي حركة = 50.
// - MACD: الـ EMA السريع بيبلّش بحيث نافذة بذرته بتخلص عند الشمعة slow−1 (متل
//   البطيء)؛ الإشارة = EMA للخط من أول قيمة صالحة.
// - Bollinger: SMA ± k × الانحراف المعياري للمجتمع (ddof = 0) على النافذة.
// ═══════════════════════════════════════════════════════════

/// متوسط متحرك بسيط على [length] قيمة (null لحد ما تكمل النافذة أو فيها null)
List<double?> smaOf(List<double?> x, int length) {
  assert(length >= 1);
  final out = List<double?>.filled(x.length, null);
  for (var t = length - 1; t < x.length; t++) {
    var sum = 0.0;
    var ok = true;
    for (var i = t - length + 1; i <= t; i++) {
      final v = x[i];
      if (v == null) {
        ok = false;
        break;
      }
      sum += v;
    }
    if (ok) out[t] = sum / length;
  }
  return out;
}

/// تنعيم أُسّي `y[t] = y[t-1] + alpha × (x[t] − y[t-1])` مبذور متل TA-Lib
/// (`core.seeded_ema`): أول ناتج = متوسط أول [length] قيمة صالحة، بمكان القيمة
/// رقم [length]. null لاحقًا = null بمكانه والحالة ما بتتغيّر.
List<double?> seededEmaOf(List<double?> x, int length, double alpha) {
  assert(length >= 1);
  final out = List<double?>.filled(x.length, null);
  var count = 0;
  var sum = 0.0;
  var seedAt = -1;
  for (var t = 0; t < x.length; t++) {
    final v = x[t];
    if (v == null) continue;
    sum += v;
    count++;
    if (count == length) {
      seedAt = t;
      break;
    }
  }
  if (seedAt < 0) return out;
  var y = sum / length;
  out[seedAt] = y;
  for (var t = seedAt + 1; t < x.length; t++) {
    final v = x[t];
    if (v == null) continue;
    y = (1 - alpha) * y + alpha * v;
    out[t] = y;
  }
  return out;
}

/// EMA بـ α = 2/(N+1)
List<double?> emaOf(List<double?> x, int length) => seededEmaOf(x, length, 2.0 / (length + 1));

/// RMA (Wilder) بـ α = 1/N
List<double?> rmaOf(List<double?> x, int length) => seededEmaOf(x, length, 1.0 / length);

/// RSI (Wilder). بلا حركة أبدًا (المتوسطين 0) = 50.
List<double?> rsiOf(List<double?> x, int length) {
  final gains = List<double?>.filled(x.length, null);
  final losses = List<double?>.filled(x.length, null);
  for (var t = 1; t < x.length; t++) {
    final a = x[t - 1], b = x[t];
    if (a == null || b == null) continue;
    final d = b - a;
    gains[t] = d > 0 ? d : 0.0;
    losses[t] = d < 0 ? -d : 0.0;
  }
  final g = rmaOf(gains, length), l = rmaOf(losses, length);
  return [
    for (var t = 0; t < x.length; t++)
      switch ((g[t], l[t])) {
        (final gv?, final lv?) => gv + lv == 0 ? 50.0 : 100.0 * gv / (gv + lv),
        _ => null,
      },
  ];
}

@immutable
final class MacdValues {
  const MacdValues({required this.macd, required this.signal, required this.histogram});

  final List<double?> macd;
  final List<double?> signal;
  final List<double?> histogram;
}

/// MACD بمحاذاة TA-Lib: الخط من الشمعة slow−1، الإشارة والـ histogram من
/// slow + signal − 2.
MacdValues macdOf(List<double?> x, {int fast = 12, int slow = 26, int signal = 9}) {
  assert(fast < slow);
  final slowLine = emaOf(x, slow);
  final fastLine = List<double?>.filled(x.length, null);
  final valid = [for (var i = 0; i < x.length; i++) if (x[i] != null) i];
  if (valid.length >= slow) {
    // بذرة السريع بتخلص بنفس شمعة بذرة البطيء
    final start = valid[slow - fast];
    final tail = emaOf(x.sublist(start), fast);
    for (var i = 0; i < tail.length; i++) {
      fastLine[start + i] = tail[i];
    }
  }
  final line = [
    for (var t = 0; t < x.length; t++)
      switch ((fastLine[t], slowLine[t])) {
        (final f?, final s?) => f - s,
        _ => null,
      },
  ];
  final sig = emaOf(line, signal);
  return MacdValues(
    macd: line,
    signal: sig,
    histogram: [
      for (var t = 0; t < x.length; t++)
        switch ((line[t], sig[t])) {
          (final m?, final s?) => m - s,
          _ => null,
        },
    ],
  );
}

@immutable
final class BollingerValues {
  const BollingerValues({required this.upper, required this.middle, required this.lower});

  final List<double?> upper;
  final List<double?> middle;
  final List<double?> lower;
}

/// Bollinger: الوسط SMA، والعرض [k] × الانحراف المعياري للمجتمع (ddof = 0)
BollingerValues bollingerOf(List<double?> x, {int length = 20, double k = 2.0}) {
  final middle = smaOf(x, length);
  final upper = List<double?>.filled(x.length, null);
  final lower = List<double?>.filled(x.length, null);
  for (var t = 0; t < x.length; t++) {
    final mean = middle[t];
    if (mean == null) continue;
    var squares = 0.0;
    for (var i = t - length + 1; i <= t; i++) {
      final d = x[i]! - mean;
      squares += d * d;
    }
    final sigma = math.sqrt(squares / length);
    upper[t] = mean + k * sigma;
    lower[t] = mean - k * sigma;
  }
  return BollingerValues(upper: upper, middle: middle, lower: lower);
}

/// إعدادات مؤشرات الرسم (ثابتة، متل قبل): SMA 20، EMA 50، Bollinger 20 / 2،
/// RSI 14، MACD 12 / 26 / 9
abstract final class ChartIndicatorSettings {
  static const int smaLength = 20;
  static const int emaLength = 50;
  static const int bollingerLength = 20;
  static const double bollingerK = 2.0;
  static const int rsiLength = 14;
  static const int macdFast = 12;
  static const int macdSlow = 26;
  static const int macdSignal = 9;
  static const double rsiOverbought = 70;
  static const double rsiOversold = 30;
}

/// نقطة على الرسم (وقت الشمعة + قيمة)
typedef IndicatorPoint = ({DateTime time, double value});

/// نقطة نطاق Bollinger
typedef BandPoint = ({DateTime time, double upper, double middle, double lower});

/// نقطة MACD (الخط + الإشارة + الـ histogram؛ الإشارة null بالإحماء)
typedef MacdPoint = ({DateTime time, double macd, double? signal, double? histogram});

/// سلاسل مؤشرات الرسم لقائمة شموع: النقاط الصالحة بس (الإحماء ما بينرسم).
/// بتنحسب مرة لكل قائمة شموع (الرسم بيخزّنها).
@immutable
final class ChartIndicatorSeries {
  const ChartIndicatorSeries._({
    required this.sma,
    required this.ema,
    required this.bollinger,
    required this.rsi,
    required this.macd,
  });

  /// [wanted] = يلي بدّه ينرسم بس (الباقي فاضي، ما بينحسب)
  factory ChartIndicatorSeries.compute(List<Candle> candles, {required Set<ChartIndicator> wanted}) {
    final closes = [for (final c in candles) c.close];
    List<IndicatorPoint> points(List<double?> values) => [
          for (var i = 0; i < candles.length; i++)
            if (values[i] case final v?) (time: candles[i].time, value: v),
        ];

    var band = const <BandPoint>[];
    if (wanted.contains(ChartIndicator.bollinger)) {
      final b = bollingerOf(closes, length: ChartIndicatorSettings.bollingerLength, k: ChartIndicatorSettings.bollingerK);
      band = [
        for (var i = 0; i < candles.length; i++)
          if ((b.upper[i], b.middle[i], b.lower[i]) case (final u?, final m?, final l?))
            (time: candles[i].time, upper: u, middle: m, lower: l),
      ];
    }
    var macd = const <MacdPoint>[];
    if (wanted.contains(ChartIndicator.macd)) {
      final m = macdOf(
        closes,
        fast: ChartIndicatorSettings.macdFast,
        slow: ChartIndicatorSettings.macdSlow,
        signal: ChartIndicatorSettings.macdSignal,
      );
      macd = [
        for (var i = 0; i < candles.length; i++)
          if (m.macd[i] case final line?)
            (time: candles[i].time, macd: line, signal: m.signal[i], histogram: m.histogram[i]),
      ];
    }
    return ChartIndicatorSeries._(
      sma: wanted.contains(ChartIndicator.sma) ? points(smaOf(closes, ChartIndicatorSettings.smaLength)) : const [],
      ema: wanted.contains(ChartIndicator.ema) ? points(emaOf(closes, ChartIndicatorSettings.emaLength)) : const [],
      bollinger: band,
      rsi: wanted.contains(ChartIndicator.rsi) ? points(rsiOf(closes, ChartIndicatorSettings.rsiLength)) : const [],
      macd: macd,
    );
  }

  final List<IndicatorPoint> sma;
  final List<IndicatorPoint> ema;
  final List<BandPoint> bollinger;
  final List<IndicatorPoint> rsi;
  final List<MacdPoint> macd;
}

/// مؤشرات الرسم (R7c: كلها محسوبة بهالملف بقواعد الخادم، ولا وحدة من Syncfusion)
enum ChartIndicator {
  sma,
  ema,
  bollinger,
  rsi,
  macd;

  /// RSI و MACD بلوحة تحت الرسم، الباقي فوق السعر
  bool get isOscillator => this == rsi || this == macd;
}
