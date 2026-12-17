import 'package:flutter/foundation.dart';

import 'instrument_catalog.dart';

/// نوع السوق - نفس `MarketType` بالـ backend (المنتج فوركس + ذهب بس)
enum MarketKind { forex, commodity }

/// أدوات المنتج بترتيب العرض - مشتقّة من [kInstrumentCatalog] (I1، المكان الوحيد)
final List<String> kProductSymbols = List.unmodifiable([for (final c in kInstrumentCatalog) c.symbol]);

/// أداة مالية (immutable). [symbol] بصيغة الـ backend: `XAU/USD` (G1: الذهب بس).
/// الاسم الكامل المترجم من `AppLocalizations.instrumentName(symbol)`.
@immutable
final class Instrument {
  const Instrument({
    required this.symbol,
    required this.kind,
    required this.precision,
    this.id,
  });

  /// معرّف الـ backend (UUID) - null بالمصدر المحاكى
  final String? id;
  final String symbol;
  final MarketKind kind;

  /// خانات السعر: 5 للأزواج، 3 للين، 2 للذهب
  final int precision;

  String get base => symbol.split('/').first;

  String get quote => symbol.split('/').last;

  String format(double price) => price.toStringAsFixed(precision);

  @override
  bool operator ==(Object other) => other is Instrument && other.symbol == symbol;

  @override
  int get hashCode => symbol.hashCode;
}

/// الأطر الزمنية بالرسم: 1m · 15m · 1h · 4h · 1D ([apiValue] نفس الـ backend)
enum Timeframe {
  m1('1m', '1m', Duration(minutes: 1)),
  m15('15m', '15m', Duration(minutes: 15)),
  h1('1h', '1h', Duration(hours: 1)),
  h4('4h', '4h', Duration(hours: 4)),
  d1('1d', '1D', Duration(days: 1));

  const Timeframe(this.apiValue, this.label, this.duration);

  final String apiValue;
  final String label;
  final Duration duration;

  /// الأطر يلي النموذج بيحلّل عليها (نفس الويب)
  static const modelTimeframes = [m15, h1, h4];

  static Timeframe? fromApi(String? value) {
    for (final tf in values) {
      if (tf.apiValue == value?.toLowerCase()) return tf;
    }
    return null;
  }

  /// بداية الشمعة يلي فيها [time] (UTC)
  DateTime bucketStart(DateTime time) {
    final ms = time.toUtc().millisecondsSinceEpoch;
    final size = duration.inMilliseconds;
    return DateTime.fromMillisecondsSinceEpoch(ms - ms % size, isUtc: true);
  }
}

/// شمعة OHLC - [time] بداية الشمعة (UTC). الصالحة بس بتوصل لهون (الـ mapper بيفلتر)
@immutable
final class Candle {
  const Candle({
    required this.time,
    required this.open,
    required this.high,
    required this.low,
    required this.close,
    required this.volume,
  });

  final DateTime time;
  final double open;
  final double high;
  final double low;
  final double close;
  final double volume;

  bool get isBullish => close >= open;

  /// نفس الشمعة مع سعر حي جديد (high/low بيتوسّعوا إذا لزم)
  Candle withPrice(double price) => Candle(
        time: time,
        open: open,
        high: price > high ? price : high,
        low: price < low ? price : low,
        close: price,
        volume: volume,
      );

  @override
  bool operator ==(Object other) =>
      other is Candle &&
      other.time == time &&
      other.open == open &&
      other.high == high &&
      other.low == low &&
      other.close == close &&
      other.volume == volume;

  @override
  int get hashCode => Object.hash(time, open, high, low, close, volume);
}

/// آخر سعر + السعر قبل 24 ساعة (للتغيّر)
@immutable
final class Quote {
  const Quote({
    required this.symbol,
    required this.price,
    required this.reference,
    required this.time,
    this.closed = false,
    this.serverChangePercent,
    this.serverChangeAbs,
    this.high24h,
    this.low24h,
    this.marketClosed,
  });

  final String symbol;
  final double price;

  /// السعر قبل 24 ساعة. Y2: من الخادم (`ref_price` = إغلاق شمعة الدقيقة قبل
  /// آخر شمعة بـ 24 ساعة بالظبط) لما `GET …/quote` موجود، وإلا من شموع الساعة.
  final double reference;
  final DateTime time;

  /// R4: السوق كان مسكّر لما انقرا السعر (آخر شمعة قديمة: ويكند / عطلة) - السعر
  /// آخر سعر قبل الإغلاق و[time] وقته. المحاكاة ما بتسكّر أبدًا.
  final bool closed;

  /// Y2: `change_24h` / `change_24h_abs` من الخادم - صالحين لـ [price] تبع
  /// القراءة بس (نبضة حيّة = سعر جديد بلاهن، التغيّر من [reference])
  final double? serverChangePercent;
  final double? serverChangeAbs;

  /// Y2: `high_24h` / `low_24h` من الخادم (null = ما انبعتوا: ما في سطر نطاق)
  final double? high24h;
  final double? low24h;

  /// Y2: `market_closed` من الخادم: true = السوق مسكّر حتى لو تقويم الجلسة
  /// بيقول مفتوح. null = ما بنعرف (خادم قديم، كاش، نبضة حيّة).
  final bool? marketClosed;

  /// نسبة التغيّر خلال 24 ساعة (+0.45 = +0.45%): رقم الخادم للسعر يلي إجا
  /// معه، وبين القراءات (live − ref) / ref (نفس المرجع، فبيضل متطابق)
  double get changePercent =>
      serverChangePercent ?? (reference == 0 ? 0 : (price - reference) / reference * 100);

  /// التغيّر بالسعر (رقم الخادم، وإلا price − reference)
  double get changeAbs => serverChangeAbs ?? price - reference;

  /// نطاق 24 ساعة معروف من الخادم؟
  bool get hasRange {
    final h = high24h;
    final l = low24h;
    return h != null && l != null && h > 0 && l > 0 && l <= h;
  }

  @override
  bool operator ==(Object other) =>
      other is Quote &&
      other.symbol == symbol &&
      other.price == price &&
      other.reference == reference &&
      other.time == time &&
      other.closed == closed &&
      other.serverChangePercent == serverChangePercent &&
      other.serverChangeAbs == serverChangeAbs &&
      other.high24h == high24h &&
      other.low24h == low24h &&
      other.marketClosed == marketClosed;

  @override
  int get hashCode => Object.hash(
        symbol,
        price,
        reference,
        time,
        closed,
        serverChangePercent,
        serverChangeAbs,
        high24h,
        low24h,
        marketClosed,
      );
}

/// حالة تدفّق الأسعار (نفس حالات الويب)
/// R5: [reconnecting] = الـ WebSocket انقطع وعم يرجع يتصل
enum FeedStatus { connecting, reconnecting, live, delayed, stale, marketClosed, offline, error }
