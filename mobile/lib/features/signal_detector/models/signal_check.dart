import 'package:flutter/foundation.dart';

// ═══════════════════════════════════════════════════════════
// فحص توصية (docs/signal-detector.md، `SignalDetectorResponse`): جواب الخادم
// كما هو. ولا حساب بالتطبيق: الدرجة والحكم والعلامات والشرح كلهم من الخادم.
// ═══════════════════════════════════════════════════════════

/// `verdict` (PROFESSIONAL_SETUP ≥ 75، HIGH_RISK_CAUTION 45–74، LIKELY_BS_TRAP < 45 - من الخادم)
enum SignalVerdict {
  professionalSetup('PROFESSIONAL_SETUP'),
  highRiskCaution('HIGH_RISK_CAUTION'),
  likelyTrap('LIKELY_BS_TRAP');

  const SignalVerdict(this.wire);

  final String wire;

  static SignalVerdict? parse(String? raw) {
    for (final v in values) {
      if (v.wire == raw) return v;
    }
    return null;
  }
}

/// `flags[].severity`: الترتيب هون = ترتيب العرض (الأخطر أول)
enum SignalSeverity {
  critical,
  high,
  warning,
  info;

  static SignalSeverity? parse(String? raw) {
    for (final v in values) {
      if (v.name == raw) return v;
    }
    return null;
  }
}

/// `extraction.direction`
enum SignalDirection {
  buy('BUY'),
  sell('SELL'),
  unknown('UNKNOWN');

  const SignalDirection(this.wire);

  final String wire;

  static SignalDirection parse(String? raw) {
    for (final v in values) {
      if (v.wire == raw) return v;
    }
    return unknown;
  }
}

/// نص بلغتين من الخادم (`{en, ar}`)
@immutable
final class Bilingual {
  const Bilingual({required this.en, required this.ar});

  final String en;
  final String ar;

  /// نص اللغة الحالية؛ فاضي → التانية (ولا مرة سطر فاضي)
  String of(String languageCode) {
    final want = languageCode == 'ar' ? ar : en;
    return want.trim().isNotEmpty ? want : (languageCode == 'ar' ? en : ar);
  }
}

/// `extraction`: شو قرأ الخادم من الرسالة
@immutable
final class SignalExtraction {
  const SignalExtraction({
    required this.symbol,
    required this.direction,
    required this.entryPrice,
    required this.entryZone,
    required this.stopLoss,
    required this.takeProfits,
    required this.openOrTrailingStop,
    required this.hypePhrases,
    required this.pureAdvertisement,
  });

  final String? symbol;
  final SignalDirection direction;
  final double? entryPrice;

  /// [low, high]
  final (double, double)? entryZone;
  final double? stopLoss;
  final List<double> takeProfits;
  final bool openOrTrailingStop;
  final List<String> hypePhrases;
  final bool pureAdvertisement;
}

/// `metrics.entry_source`
enum SignalEntrySource { entry, zone, live }

/// `metrics`: الأرقام كما حسبها الخادم
@immutable
final class SignalMetrics {
  const SignalMetrics({
    this.entryReference,
    this.entrySource,
    this.slPoints,
    this.tp1Points,
    this.riskReward,
    this.riskRewardFormatted,
    this.livePrice,
    this.liveDeviation,
    this.liveDeviationPoints,
  });

  final double? entryReference;
  final SignalEntrySource? entrySource;
  final double? slPoints;
  final double? tp1Points;
  final double? riskReward;

  /// "1 : 3.00" (من الخادم، بينعرض متل ما هو)
  final String? riskRewardFormatted;
  final double? livePrice;

  /// الدخول ناقص السعر الحالي، بالدولار (موجب = الدخول فوق السوق)
  final double? liveDeviation;
  final double? liveDeviationPoints;
}

/// علامة تحذير وحدة
@immutable
final class SignalFlag {
  const SignalFlag({
    required this.code,
    required this.severity,
    required this.penalty,
    required this.title,
    required this.text,
  });

  final String code;
  final SignalSeverity severity;

  /// النقاط المخصومة (0 = علامة معلومة)
  final int penalty;
  final Bilingual title;
  final Bilingual text;
}

/// `meta.method`
enum SignalReadMethod { model, rules }

/// `meta.live_price_source`
enum SignalPriceSource { request, market }

@immutable
final class SignalCheckMeta {
  const SignalCheckMeta({
    required this.method,
    this.model,
    this.note,
    this.priceSource,
    this.priceAt,
  });

  final SignalReadMethod method;
  final String? model;

  /// ليش انقرت بالقواعد (نص الخادم، إنجليزي)
  final String? note;
  final SignalPriceSource? priceSource;

  /// وقت شمعة السعر (UTC)
  final DateTime? priceAt;
}

/// جواب `POST /ai/signal-detector` كامل
@immutable
final class SignalCheck {
  const SignalCheck({
    required this.extraction,
    required this.metrics,
    required this.flags,
    required this.score,
    required this.verdict,
    required this.explanation,
    required this.meta,
    required this.disclaimer,
  });

  final SignalExtraction extraction;
  final SignalMetrics metrics;

  /// بترتيب الخادم
  final List<SignalFlag> flags;

  /// 0–100
  final int score;
  final SignalVerdict verdict;
  final Bilingual explanation;
  final SignalCheckMeta meta;
  final String? disclaimer;

  /// للعرض: الأخطر أول (critical → high → warning → info)، وبنفس الخطورة
  /// بترتيب الخادم. ترتيب بس، ولا حساب.
  List<SignalFlag> get flagsBySeverity {
    final indexed = flags.indexed.toList()
      ..sort((a, b) {
        final bySeverity = a.$2.severity.index.compareTo(b.$2.severity.index);
        return bySeverity != 0 ? bySeverity : a.$1.compareTo(b.$1);
      });
    return [for (final (_, f) in indexed) f];
  }
}

/// فحص بهالجلسة (بالذاكرة بس، ولا مرة على القرص)
@immutable
final class SignalCheckEntry {
  const SignalCheckEntry({required this.id, required this.at, required this.preview, required this.result});

  final String id;
  final DateTime at;

  /// أول سطر من الرسالة (مقصوص) - بالذاكرة بس
  final String preview;
  final SignalCheck result;
}

/// نوع الفشل (النص من signal_detector_labels.dart)
enum SignalCheckFailureKind {
  offline,
  timeout,

  /// 422 على `text` (فاضي / فراغات / أطول من 800)
  invalidText,

  /// 400 / 422 غير هيك
  invalid,
  unauthorized,
  forbidden,

  /// 404: المسار مش موجود عالخادم
  notFound,

  /// 409
  conflict,

  /// 429 (مع `Retry-After`)
  rateLimited,

  /// 503: مشغول
  busy,
  server,
  generic,
}

@immutable
final class SignalCheckFailure implements Exception {
  const SignalCheckFailure(this.kind, {this.code, this.retryAfter, this.serverMessage});

  final SignalCheckFailureKind kind;

  /// `detail.code` إذا الخادم بعته
  final String? code;
  final Duration? retryAfter;

  /// نص الخادم (للرموز غير المعروفة بس)
  final String? serverMessage;

  @override
  String toString() => 'SignalCheckFailure(${kind.name}${code == null ? '' : ', $code'})';
}
