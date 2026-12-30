// فحص توصية: خادم وهمي بالذاكرة (ولا مرة الشبكة) + أجسام JSON على شكل
// `SignalDetectorResponse` (backend/app/schemas/signal_detector.py).

import 'dart:async';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/features/signal_detector/data/signal_detector_dto.dart';
import 'package:trading_app/features/signal_detector/data/signal_detector_repository.dart';
import 'package:trading_app/features/signal_detector/models/signal_check.dart';

/// علامة (`SignalFlagRead`)
Map<String, Object?> flagJson(
  String code,
  String severity,
  int penalty, {
  String? titleEn,
  String? titleAr,
  String? en,
  String? ar,
}) =>
    {
      'code': code,
      'severity': severity,
      'penalty': penalty,
      'title': {'en': titleEn ?? 'Title $code', 'ar': titleAr ?? 'عنوان $code'},
      'en': en ?? 'Text for $code.',
      'ar': ar ?? 'نص العلامة $code.',
    };

/// جواب كامل. [overrides] بيغلب الحقول؛ مفتاح قيمته null بيضل null.
Map<String, Object?> signalCheckJson({
  int score = 100,
  String verdict = 'PROFESSIONAL_SETUP',
  List<Map<String, Object?>> flags = const [],
  String method = 'model',
  String? model = 'gemini-2.5-flash',
  String? note,
  String? priceSource = 'market',
  String? priceAt = '2026-10-21T14:00:00Z',
  Map<String, Object?> extraction = const {},
  Map<String, Object?> metrics = const {},
  String explanationEn = 'Professional setup: credibility score 100 out of 100.',
  String explanationAr = 'إعداد احترافي: درجة المصداقية 100 من 100.',
}) =>
    {
      'extraction': {
        'symbol': 'XAUUSD',
        'direction': 'BUY',
        'entry_price': 4120.0,
        'entry_zone': null,
        'stop_loss': 4118.0,
        'take_profits': [4126.0, 4130.0],
        'has_open_or_trailing_sl': false,
        'hype_phrases': <String>[],
        'is_pure_advertisement': false,
        ...extraction,
      },
      'metrics': {
        'entry_reference': 4120.0,
        'entry_source': 'entry',
        'sl_points': 200.0,
        'tp1_points': 600.0,
        'risk_reward_ratio': 3.0,
        'risk_reward_formatted': '1 : 3.00',
        'live_price': 4120.5,
        'live_price_deviation': -0.5,
        'live_price_deviation_points': 50.0,
        ...metrics,
      },
      'flags': flags,
      'credibility_score': score,
      'verdict': verdict,
      'explanation': {'en': explanationEn, 'ar': explanationAr},
      'meta': {
        'method': method,
        'model': model,
        'note': note,
        'live_price_source': priceSource,
        'live_price_at': priceAt,
      },
      'disclaimer': 'Educational risk analysis only, not financial advice.',
    };

SignalCheck parseSignalCheck(Map<String, Object?> json) => signalCheckFromJson(Json(json))!;

/// خادم الفحص بالذاكرة
final class FakeSignalDetectorRepository implements SignalDetectorRepository {
  FakeSignalDetectorRepository({SignalCheck? result}) : result = result ?? parseSignalCheck(signalCheckJson());

  SignalCheck result;

  /// الطلب الجاي بيفشل بهاد (وبعدين بيرجع طبيعي)
  Object? nextError;

  /// الطلب بيستنى هالبوابة (حالة "جارٍ الفحص")
  Completer<void>? gate;

  final List<String> sent = [];

  @override
  Future<SignalCheck> check(String text) async {
    sent.add(text);
    final g = gate;
    if (g != null) await g.future;
    final error = nextError;
    if (error != null) {
      nextError = null;
      throw signalFailureFrom(error);
    }
    return result;
  }
}
