import 'dart:async';

import '../models/market_models.dart';

/// مصدر بيانات السوق - الطبقة الوحيدة يلي بتتبدّل لما ينربط الـ API
///
/// الشاشات والـ providers بيعرفوا هالواجهة بس. للربط الحقيقي: اعمل
/// `ApiMarketDataRepository` (Dio + WebSocket) وبدّل `marketDataRepositoryProvider`.
abstract interface class MarketDataRepository {
  Future<List<Instrument>> instruments();

  /// آخر [limit] شمعة مرتّبة تصاعديًا (الأخيرة ممكن تكون لسّا مفتوحة)
  Future<List<Candle>> candles(String symbol, Timeframe timeframe, {int limit});

  /// آخر سعر لكل أداة
  Future<List<Quote>> quotes();

  /// تحديثات الأسعار الحيّة (دفعة لكل الأدوات بكل نبضة)
  Stream<List<Quote>> ticks();

  /// R5: الشمعة الحالية لـ ([symbol]، [timeframe]) من الخادم كل ما تتغيّر (نفس
  /// `time` = نفس الشمعة، `time` أحدث = شمعة جديدة). فاضية = ما في تدفّق شموع.
  Stream<Candle> liveCandles(String symbol, Timeframe timeframe);
}
