import '../../../core/data/json.dart';
import '../models/signal_check.dart';

// ═══════════════════════════════════════════════════════════
// `SignalDetectorResponse` (backend/app/schemas/signal_detector.py) → [SignalCheck].
// قراءة بس: الحقل الناقص بيرجع null، والحقول الأساسية (الدرجة، الحكم، الشرح،
// الطريقة) لازم تكون موجودة وإلا الجواب كله مش مقروء (null).
// ═══════════════════════════════════════════════════════════

Bilingual? _bilingual(Json? json) {
  final en = json?.string('en');
  final ar = json?.string('ar');
  if (en == null && ar == null) return null;
  return Bilingual(en: en ?? '', ar: ar ?? '');
}

List<double> _numbers(Object? raw) => [
      if (raw is List)
        for (final v in raw)
          if (v is num && v.isFinite) v.toDouble(),
    ];

List<String> _strings(Object? raw) => [
      if (raw is List)
        for (final v in raw)
          if (v is String && v.trim().isNotEmpty) v,
    ];

SignalExtraction signalExtractionFromJson(Json? json) {
  final zone = _numbers(json?.raw['entry_zone']);
  final symbol = json?.string('symbol')?.trim();
  return SignalExtraction(
    symbol: symbol == null || symbol.isEmpty ? null : symbol,
    direction: SignalDirection.parse(json?.string('direction')),
    entryPrice: json?.number('entry_price'),
    entryZone: zone.length == 2 ? (zone[0], zone[1]) : null,
    stopLoss: json?.number('stop_loss'),
    takeProfits: _numbers(json?.raw['take_profits']),
    openOrTrailingStop: json?.boolean('has_open_or_trailing_sl') ?? false,
    hypePhrases: _strings(json?.raw['hype_phrases']),
    pureAdvertisement: json?.boolean('is_pure_advertisement') ?? false,
  );
}

SignalMetrics signalMetricsFromJson(Json? json) {
  final formatted = json?.string('risk_reward_formatted')?.trim();
  return SignalMetrics(
    entryReference: json?.number('entry_reference'),
    entrySource: switch (json?.string('entry_source')) {
      'entry' => SignalEntrySource.entry,
      'zone' => SignalEntrySource.zone,
      'live' => SignalEntrySource.live,
      _ => null,
    },
    slPoints: json?.number('sl_points'),
    tp1Points: json?.number('tp1_points'),
    riskReward: json?.number('risk_reward_ratio'),
    riskRewardFormatted: formatted == null || formatted.isEmpty ? null : formatted,
    livePrice: json?.number('live_price'),
    liveDeviation: json?.number('live_price_deviation'),
    liveDeviationPoints: json?.number('live_price_deviation_points'),
  );
}

/// علامة مش مقروءة (خطورة مش معروفة، بلا عنوان) بتنشال
SignalFlag? signalFlagFromJson(Json json) {
  final code = json.string('code');
  final severity = SignalSeverity.parse(json.string('severity'));
  final title = _bilingual(json.object('title'));
  if (code == null || severity == null || title == null) return null;
  return SignalFlag(
    code: code,
    severity: severity,
    penalty: json.integer('penalty') ?? 0,
    title: title,
    text: Bilingual(en: json.string('en') ?? '', ar: json.string('ar') ?? ''),
  );
}

SignalCheckMeta? signalMetaFromJson(Json? json) {
  final method = switch (json?.string('method')) {
    'model' => SignalReadMethod.model,
    'rules' => SignalReadMethod.rules,
    _ => null,
  };
  if (method == null) return null;
  String? text(String key) {
    final v = json?.string(key)?.trim();
    return v == null || v.isEmpty ? null : v;
  }

  return SignalCheckMeta(
    method: method,
    model: text('model'),
    note: text('note'),
    priceSource: switch (json?.string('live_price_source')) {
      'request' => SignalPriceSource.request,
      'market' => SignalPriceSource.market,
      _ => null,
    },
    priceAt: json?.dateTime('live_price_at'),
  );
}

/// null = الجواب مش مقروء
SignalCheck? signalCheckFromJson(Json? json) {
  if (json == null) return null;
  final score = json.integer('credibility_score');
  final verdict = SignalVerdict.parse(json.string('verdict'));
  final explanation = _bilingual(json.object('explanation'));
  final meta = signalMetaFromJson(json.object('meta'));
  if (score == null || score < 0 || score > 100 || verdict == null || explanation == null || meta == null) {
    return null;
  }
  final disclaimer = json.string('disclaimer')?.trim();
  return SignalCheck(
    extraction: signalExtractionFromJson(json.object('extraction')),
    metrics: signalMetricsFromJson(json.object('metrics')),
    flags: mapValid(json.objects('flags'), signalFlagFromJson),
    score: score,
    verdict: verdict,
    explanation: explanation,
    meta: meta,
    disclaimer: disclaimer == null || disclaimer.isEmpty ? null : disclaimer,
  );
}
