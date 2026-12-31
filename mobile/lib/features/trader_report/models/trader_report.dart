import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';

// ═══════════════════════════════════════════════════════════
// تقرير المتداول (MOBILE-TRADER-REPORT) - نسخة التطبيق من JSON المحرّك
// ═══════════════════════════════════════════════════════════
//
// الشكل: تقرير المحرّك (schema v3، `trader-eval/0.7`، ai-service/app/trader)
// متل ما بيرجّعه `POST /me/trader/evaluate`. القراءة متسامحة: حقل مش معروف
// بينتجاهل، حقل اختياري ناقص = null، ولا شي بيرمي. بتقبل كمان شكل الخدمة
// الوهمية (`account`، `rule_score` / `final_score` بالجذر، `narrative.mode`)
// حتى نفس الشاشة تشتغل مع الاتنين.
//
// المفاتيح (أنماط المتداول، advice_key، الأسباب) بتضل نص المحرّك هون؛
// الترجمة للعربي بـ widgets/trader_labels.dart (مفتاح مش معروف = نص عام).

/// أقل عدد صفقات مغلقة بالمحرّك (التقرير ما بيبعت الحد، فهون رقم واحد بس):
/// - الدرجة: `[minimum] no_score_below` (config/score_v3.toml)
/// - نمط المتداول: `MIN_TRADES` (classifier.py)
/// - نقاط الضعف و"ماذا لو": `MIN_HISTORY` (weak_points.py)
/// الثلاثة 10 هلق؛ اختبار بيقارنهم بالمحرّك (trader_report_engine_numbers_test).
const int kTraderMinTrades = 10;

/// تحت هالعدد الثقة منخفضة (`[minimum] low_confidence_below`, config/score_v3.toml)
const int kTraderLowConfidenceBelow = 30;

/// أقل عدد أيام تداول لنطاق الثقة (`MIN_TRADING_DAYS`، engine/bootstrap.py)؛
/// أقل منه = `band.reason == too_few_trading_days`
const int kTraderMinBandDays = 3;

/// `band.reason` لما الأيام أقل من [kTraderMinBandDays]
const String kTooFewTradingDays = 'too_few_trading_days';

/// الأنماط التمانية بترتيب المحرّك (`trader_type.probabilities`)
const List<String> kTraderTypes = [
  'conservative',
  'disciplined',
  'aggressive',
  'gambler',
  'revenge',
  'martingale',
  'overtrader',
  'novice',
];

/// المفاتيح يلي بتنشال قبل الحفظ عالجهاز (الصفقات والشموع والبيانات الخام)
const List<String> kTrimmedReportKeys = ['trades', 'candles', 'daily_metrics', 'rules', 'profile', 'features'];

@immutable
final class ReportPeriod {
  const ReportPeriod({this.from, this.to});

  /// أول وآخر صفقة (تاريخ بس، UTC)
  final DateTime? from;
  final DateTime? to;

  static ReportPeriod fromJson(Json root) {
    final input = root.object('input_summary')?.object('period');
    final account = root.object('account')?.object('period');
    return ReportPeriod(
      from: _date(input?.string('first_deal')) ?? _date(account?.string('from')),
      to: _date(input?.string('last_deal')) ?? _date(account?.string('to')),
    );
  }
}

@immutable
final class InputSummary {
  const InputSummary({this.currency, this.accountMasked, this.closedPositions, this.reportFormat});

  final String? currency;

  /// رقم الحساب مقنّع من المحرّك (`account_masked`، مثلًا `****1234`)
  final String? accountMasked;
  final int? closedPositions;

  /// `html` / `xlsx` / ...
  final String? reportFormat;

  static InputSummary fromJson(Json root) {
    final input = root.object('input_summary');
    final account = root.object('account');
    return InputSummary(
      currency: _nonEmpty(input?.string('currency')) ?? _nonEmpty(account?.string('currency')),
      accountMasked: _nonEmpty(input?.string('account_masked')),
      closedPositions: input?.object('counts')?.integer('positions_closed') ?? account?.integer('trades'),
      reportFormat: _nonEmpty(input?.string('report_format')),
    );
  }
}

@immutable
final class AxisScore {
  const AxisScore({required this.id, this.score, this.reason});

  /// `risk` / `discipline` / `psychology` / `entry_quality` / `performance`
  final String id;
  final double? score;
  final String? reason;
}

@immutable
final class RuleScore {
  const RuleScore({
    required this.status,
    this.reason,
    this.confidence,
    this.trades,
    this.total,
    this.grade,
    this.axes = const [],
    this.capsApplied = const [],
    this.pointsLost = const [],
  });

  /// `scored` / `not_scored` (الوهمي: `ok`)
  final String status;
  final String? reason;

  /// `full` / `low`
  final String? confidence;
  final int? trades;
  final double? total;

  /// الخدمة الوهمية بس (المحرّك ما بيعطي تقدير لدرجة القواعد)
  final String? grade;
  final List<AxisScore> axes;

  /// `martingale` / `no_stop_majority` (سقف على الدرجة)
  final List<String> capsApplied;
  final List<({String feature, double pointsLost})> pointsLost;

  bool get isScored => total != null && status != 'not_scored';

  static RuleScore? fromJson(Json? json) {
    if (json == null) return null;
    final axes = <AxisScore>[];
    final rawAxes = json.object('axes');
    if (rawAxes != null) {
      for (final entry in rawAxes.raw.entries) {
        final axis = Json.from(entry.value);
        if (axis == null) continue;
        axes.add(AxisScore(id: entry.key, score: axis.number('score'), reason: _nonEmpty(axis.string('reason'))));
      }
    }
    return RuleScore(
      status: json.string('status') ?? 'not_scored',
      reason: _nonEmpty(json.string('reason')),
      confidence: _nonEmpty(json.string('confidence')),
      trades: json.integer('trades'),
      total: json.number('total') ?? json.number('value'),
      grade: _nonEmpty(json.string('grade')),
      axes: axes,
      capsApplied: [
        for (final cap in json.objects('caps_applied'))
          if (_nonEmpty(cap.string('id')) case final id?) id,
      ],
      pointsLost: [
        for (final p in json.objects('points_lost'))
          if (_nonEmpty(p.string('feature')) case final feature?) (feature: feature, pointsLost: p.number('points_lost') ?? 0),
      ],
    );
  }
}

@immutable
final class OutcomeScore {
  const OutcomeScore({required this.status, this.reason, this.value});

  /// `scored` / `not_scored` / `withheld`
  final String status;
  final String? reason;
  final double? value;

  static OutcomeScore? fromJson(Json? json) {
    if (json == null) return null;
    return OutcomeScore(
      status: json.string('status') ?? 'not_scored',
      reason: _nonEmpty(json.string('reason')),
      value: json.number('value'),
    );
  }
}

@immutable
final class FinalScore {
  const FinalScore({
    required this.status,
    this.value,
    this.grade,
    this.bandLow,
    this.bandHigh,
    this.bandReason,
    this.reason,
    this.priceCoverage,
  });

  /// `scored` / `not_scored` / `withheld`
  final String status;
  final double? value;

  /// `A`–`E`
  final String? grade;
  final double? bandLow;
  final double? bandHigh;

  /// `too_few_trading_days` / `too_few_usable_resamples`
  final String? bandReason;

  /// `prices_unavailable`، أو نص المحرّك ("fewer than 10 closed trades"، ...)
  final String? reason;

  /// 0–1: حصة الصفقات يلي إلها أسعار (بس مع `prices_unavailable`)
  final double? priceCoverage;

  bool get isScored => status == 'scored' && value != null;
  bool get hasBand => bandLow != null && bandHigh != null;

  static FinalScore? fromJson(Json? json) {
    if (json == null) return null;
    final band = json.object('band');
    final grade = _nonEmpty(json.string('grade'))?.toUpperCase();
    return FinalScore(
      status: json.string('status') ?? 'not_scored',
      value: json.number('value'),
      grade: grade,
      bandLow: band?.number('low'),
      bandHigh: band?.number('high'),
      bandReason: _nonEmpty(band?.string('reason')),
      reason: _nonEmpty(json.string('reason')),
      priceCoverage: json.number('price_coverage'),
    );
  }
}

@immutable
final class TraderScores {
  const TraderScores({this.rule, this.outcome, this.finalScore});

  final RuleScore? rule;
  final OutcomeScore? outcome;
  final FinalScore? finalScore;

  static TraderScores fromJson(Json root) {
    // المحرّك: تحت `scores`؛ الخدمة الوهمية: بالجذر
    final scores = root.object('scores') ?? root;
    return TraderScores(
      rule: RuleScore.fromJson(scores.object('rule_score')),
      outcome: OutcomeScore.fromJson(scores.object('outcome_score')),
      finalScore: FinalScore.fromJson(scores.object('final_score')),
    );
  }
}

@immutable
final class StyleChange {
  const StyleChange({required this.status, this.earlyType, this.recentType});

  /// `detected` / `not_detected` / `not_assessed`
  final String status;
  final String? earlyType;
  final String? recentType;

  bool get detected => status == 'detected' && earlyType != null && recentType != null;
}

@immutable
final class TraderType {
  const TraderType({
    required this.status,
    this.reason,
    this.label,
    this.topType,
    this.topProbability,
    this.unclear = false,
    this.unclearReasons = const [],
    this.probabilities = const {},
    this.styleChange,
    this.note,
  });

  /// `classified` / `insufficient_history`
  final String status;
  final String? reason;

  /// أحد الأنماط التمانية، أو "Mixed / unclear profile"
  final String? label;
  final String? topType;
  final double? topProbability;
  final bool unclear;

  /// `low_probability` / `out_of_distribution`
  final List<String> unclearReasons;

  /// نمط → احتمال (0–1)
  final Map<String, double> probabilities;
  final StyleChange? styleChange;

  /// موجود بس لما درجة النتائج محجوبة (النمط بلا خصائص الأسعار)
  final String? note;

  bool get isClassified => status == 'classified';

  static TraderType? fromJson(Json? json) {
    if (json == null) return null;
    final probs = <String, double>{};
    final rawProbs = json.object('probabilities');
    if (rawProbs != null) {
      for (final entry in rawProbs.raw.entries) {
        final v = entry.value;
        if (v is num && v.isFinite) probs[entry.key] = v.toDouble();
      }
    }
    final change = json.object('style_change');
    return TraderType(
      status: json.string('status') ?? 'insufficient_history',
      reason: _nonEmpty(json.string('reason')),
      label: _nonEmpty(json.string('label')),
      topType: _nonEmpty(json.string('top_type')),
      topProbability: json.number('top_probability'),
      unclear: json.boolean('unclear') ?? false,
      unclearReasons: _strings(json.raw['unclear_reasons']),
      probabilities: probs,
      styleChange: change == null
          ? null
          : StyleChange(
              status: change.string('status') ?? 'not_assessed',
              earlyType: _nonEmpty(change.object('early')?.string('top_type')),
              recentType: _nonEmpty(change.object('recent')?.string('top_type')),
            ),
      note: _nonEmpty(json.string('note')),
    );
  }
}

@immutable
final class WeakPointEvidence {
  const WeakPointEvidence({this.trades, this.netPnl, this.netShareOfStart, this.meanR, this.restMeanR, this.outcomePoints});

  final int? trades;
  final double? netPnl;

  /// صافي النتيجة كحصة من الرصيد الابتدائي (−0.05 = −5%)
  final double? netShareOfStart;
  final double? meanR;
  final double? restMeanR;

  /// نقطة ضعف من شرح النموذج: كم نقطة بترتفع درجة النتائج لو المجموعة بالمتوسط
  final double? outcomePoints;
}

@immutable
final class WeakPointSkip {
  const WeakPointSkip({this.balanceBefore, this.balanceAfter, this.drawdownBefore, this.drawdownAfter});

  final double? balanceBefore;
  final double? balanceAfter;

  /// أكبر تراجع، حصة (0.12 = 12%)
  final double? drawdownBefore;
  final double? drawdownAfter;

  bool get hasBalance => balanceBefore != null && balanceAfter != null;
  bool get hasDrawdown => drawdownBefore != null && drawdownAfter != null;
}

@immutable
final class Validation {
  const Validation({required this.detector, required this.status, this.caveat});

  final String detector;

  /// `validated` / `validated with caveat` / `experimental`
  final String status;
  final String? caveat;
}

@immutable
final class WeakPoint {
  const WeakPoint({
    required this.id,
    required this.kind,
    required this.tier,
    required this.adviceKey,
    this.detectors = const [],
    this.evidence,
    this.validation = const [],
    this.skip,
    this.skipReason,
  });

  /// `segment:<id>` / `detector:<a+b>` / `model:<group>`
  final String id;

  /// `segment` / `detector` / `model`
  final String kind;

  /// `behavioural` / `calendar` / `model`
  final String tier;
  final String adviceKey;
  final List<String> detectors;
  final WeakPointEvidence? evidence;
  final List<Validation> validation;

  /// "بلا هالصفقات" (تقدير بأثر رجعي)
  final WeakPointSkip? skip;

  /// `trades_profitable` / `no_balance`
  final String? skipReason;

  /// `segment:session:asia` → `asia`، `segment:weekday:mon` → `mon`
  String? get segmentValue {
    final parts = id.split(':');
    return parts.length >= 3 ? parts.sublist(2).join(':') : null;
  }

  static WeakPoint? fromJson(Json json) {
    final id = _nonEmpty(json.string('id'));
    final advice = _nonEmpty(json.string('advice_key'));
    if (id == null || advice == null) return null;
    final ev = json.object('evidence');
    final whatIf = json.object('what_if');
    final skip = whatIf?.object('skip');
    return WeakPoint(
      id: id,
      kind: json.string('kind') ?? '',
      tier: json.string('tier') ?? '',
      adviceKey: advice,
      detectors: _strings(json.raw['detectors']),
      evidence: ev == null
          ? null
          : WeakPointEvidence(
              trades: ev.integer('trades'),
              netPnl: ev.number('net_pnl'),
              netShareOfStart: ev.number('net_pnl_share_of_start'),
              meanR: ev.number('mean_r'),
              restMeanR: ev.number('rest_mean_r'),
              outcomePoints: ev.number('outcome_score_points'),
            ),
      validation: [
        for (final v in json.objects('validation_status'))
          if (_nonEmpty(v.string('detector')) case final d?) Validation(detector: d, status: v.string('status') ?? '', caveat: _nonEmpty(v.string('caveat'))),
      ],
      skip: skip == null
          ? null
          : WeakPointSkip(
              balanceBefore: skip.number('final_balance_before'),
              balanceAfter: skip.number('final_balance_after'),
              drawdownBefore: skip.number('max_drawdown_before'),
              drawdownAfter: skip.number('max_drawdown_after'),
            ),
      skipReason: _nonEmpty(whatIf?.string('skip_reason')),
    );
  }
}

@immutable
final class WeakPoints {
  const WeakPoints({required this.status, this.reason, this.items = const [], this.startingBalance});

  /// `assessed` / `not_assessed`
  final String status;
  final String? reason;
  final List<WeakPoint> items;
  final double? startingBalance;

  static const WeakPoints none = WeakPoints(status: 'not_assessed');

  static WeakPoints fromJson(Json? json) {
    if (json == null) return none;
    return WeakPoints(
      status: json.string('status') ?? 'not_assessed',
      reason: _nonEmpty(json.string('reason')),
      items: mapValid(json.objects('items'), WeakPoint.fromJson),
      startingBalance: json.number('starting_balance'),
    );
  }
}

@immutable
final class WhatIf {
  const WhatIf({
    required this.rule,
    required this.adviceKey,
    required this.status,
    this.reason,
    this.tradesAffected,
    this.netBefore,
    this.netAfter,
    this.drawdownBefore,
    this.drawdownAfter,
  });

  /// `fixed_1pct_risk` / `no_trade_30min_after_loss`
  final String rule;
  final String adviceKey;

  /// `computed` / `not_available`
  final String status;

  /// `too_few_trades` / `no_balance`
  final String? reason;
  final int? tradesAffected;
  final double? netBefore;
  final double? netAfter;
  final double? drawdownBefore;
  final double? drawdownAfter;

  bool get isComputed => status == 'computed';

  static WhatIf? fromJson(Json json) {
    final rule = _nonEmpty(json.string('rule'));
    if (rule == null) return null;
    return WhatIf(
      rule: rule,
      adviceKey: _nonEmpty(json.string('advice_key')) ?? 'whatif_$rule',
      status: json.string('status') ?? 'not_available',
      reason: _nonEmpty(json.string('reason')),
      tradesAffected: json.integer('trades_affected'),
      netBefore: json.number('net_pnl_before'),
      netAfter: json.number('net_pnl_after'),
      drawdownBefore: json.number('max_drawdown_before'),
      drawdownAfter: json.number('max_drawdown_after'),
    );
  }
}

@immutable
final class TraderNarrative {
  const TraderNarrative({required this.text, this.lang, this.source, this.fallbackReason, this.disclosure});

  final String text;

  /// `ar` / `en`
  final String? lang;

  /// `llm` / `template` (الوهمي: `mode`)
  final String? source;

  /// `no_key` / `template_only` / `timeout` / `llm_error` / `rejected` / `rejected_twice` / `time_budget`
  final String? fallbackReason;
  final String? disclosure;

  bool get byModel => source == 'llm';

  static TraderNarrative? fromJson(Json? json) {
    final text = _nonEmpty(json?.string('text'));
    if (json == null || text == null) return null;
    return TraderNarrative(
      text: text,
      lang: _nonEmpty(json.string('lang')),
      source: _nonEmpty(json.string('source')) ?? _nonEmpty(json.string('mode')),
      fallbackReason: _nonEmpty(json.string('fallback_reason')),
      disclosure: _nonEmpty(json.string('disclosure')),
    );
  }
}

@immutable
final class DataQualityIssue {
  const DataQualityIssue({required this.code, required this.severity});

  final String code;

  /// `info` / `warning` / `error`
  final String severity;
}

/// ليش عنصر ما انقدر يتقيّم: من `status` و`needed` بكل عنصر من `insufficient_evidence`
/// (analysis/sections.py). الترتيب = ترتيب العرض.
enum EvidenceGap { prices, days, trades, spread, clock, calendar, stop, currency, open, data }

/// سبب واحد من `status` المحرّك ونص `needed` (إنجليزي حر، مثلًا "needs 2 more complete
/// active days"، "candles"، "grade B bars"، "a resolved time offset")
EvidenceGap evidenceGapOf(String status, String needed) {
  final st = status.toLowerCase();
  final nd = needed.toLowerCase();
  bool any(List<String> words) => words.any((w) => st.contains(w) || nd.contains(w));
  if (any(['offset'])) return EvidenceGap.clock;
  if (any(['calendar'])) return EvidenceGap.calendar;
  if (any(['candle', 'pending_prices', 'context_grade']) || nd.contains('bars')) return EvidenceGap.prices;
  if (nd.contains('day')) return EvidenceGap.days;
  if (any(['spread'])) return EvidenceGap.spread;
  if (any(['stop'])) return EvidenceGap.stop;
  if (any(['non_usd', 'usd account'])) return EvidenceGap.currency;
  if (any(['open_position'])) return EvidenceGap.open;
  if (nd.contains('trade') || nd.contains('cycle') || nd.contains('episode') || nd.contains('close')) return EvidenceGap.trades;
  return EvidenceGap.data;
}

@immutable
final class ReportWarnings {
  const ReportWarnings({
    this.insufficientEvidence = 0,
    this.insufficientBySource = const {},
    this.gapsBySource = const {},
    this.issues = const [],
    this.otherSymbols = 0,
    this.balanceMismatch = false,
  });

  /// عدد العناصر يلي ما انقدر تتقيّم (`insufficient_evidence`)
  final int insufficientEvidence;

  /// `profile` / `rules` / `context` → عدد
  final Map<String, int> insufficientBySource;

  /// `profile` / `rules` / `context` → الأسباب (بلا تكرار، بترتيب [EvidenceGap])
  final Map<String, List<EvidenceGap>> gapsBySource;
  final List<DataQualityIssue> issues;

  /// صفقات على أدوات غير الذهب (ما انحسبت)
  final int otherSymbols;

  /// سلسلة الرصيد ما طابقت (`data_quality.balance_chain.status == mismatch`)
  final bool balanceMismatch;

  static ReportWarnings fromJson(Json root) {
    final missing = root.objects('insufficient_evidence');
    final bySource = <String, int>{};
    final gaps = <String, Set<EvidenceGap>>{};
    for (final m in missing) {
      final source = m.string('source') ?? 'other';
      bySource[source] = (bySource[source] ?? 0) + 1;
      final status = m.string('status') ?? '';
      final needed = _strings(m.raw['needed']);
      final set = gaps.putIfAbsent(source, () => <EvidenceGap>{});
      if (needed.isEmpty) {
        if (status.isNotEmpty) set.add(evidenceGapOf(status, ''));
      } else {
        for (final n in needed) {
          set.add(evidenceGapOf(status, n));
        }
      }
    }
    final quality = root.object('data_quality');
    final issues = <DataQualityIssue>[];
    final seen = <String>{};
    for (final i in quality?.objects('issues') ?? const <Json>[]) {
      final code = _nonEmpty(i.string('code'));
      // سطر واحد لكل رمز (نفس المشكلة ممكن تتكرّر على كل صف)
      if (code == null || !seen.add(code)) continue;
      issues.add(DataQualityIssue(code: code, severity: i.string('severity') ?? 'info'));
    }
    final others = root.raw['other_symbols'];
    final excluded = quality?.object('excluded')?.integer('non_gold_positions');
    return ReportWarnings(
      insufficientEvidence: missing.length,
      insufficientBySource: bySource,
      gapsBySource: {
        for (final e in gaps.entries)
          if (e.value.isNotEmpty) e.key: (e.value.toList()..sort((a, b) => a.index.compareTo(b.index))),
      },
      issues: issues,
      otherSymbols: (others is List ? others.length : null) ?? root.integer('other_symbols_count') ?? excluded ?? 0,
      balanceMismatch: quality?.object('balance_chain')?.string('status') == 'mismatch',
    );
  }
}

@immutable
final class EngineInfo {
  const EngineInfo({this.version, this.schemaVersion, this.generatedAt});

  /// `trader-eval/0.7`
  final String? version;
  final int? schemaVersion;
  final DateTime? generatedAt;

  static EngineInfo fromJson(Json root) {
    final header = root.object('header');
    return EngineInfo(
      version: _nonEmpty(root.object('engine')?.string('version')),
      schemaVersion: header?.integer('report_schema_version') ?? root.integer('schema_version'),
      generatedAt: header?.dateTime('generated_at'),
    );
  }
}

/// التقرير كله. [raw] = الـ JSON (بعد [trimReportJson] لما ينحفظ).
@immutable
final class TraderReport {
  const TraderReport({
    required this.raw,
    required this.period,
    required this.input,
    required this.scores,
    required this.weakPoints,
    required this.whatIf,
    required this.warnings,
    required this.engine,
    this.traderType,
    this.narrative,
    this.fake = false,
  });

  final Map<String, Object?> raw;
  final ReportPeriod period;
  final InputSummary input;
  final TraderScores scores;
  final TraderType? traderType;
  final WeakPoints weakPoints;
  final List<WhatIf> whatIf;
  final TraderNarrative? narrative;
  final ReportWarnings warnings;
  final EngineInfo engine;

  /// جواب الخدمة الوهمية (`fake: true`)
  final bool fake;

  /// null = مش تقرير (مش Map، أو ما فيه ولا قسم معروف)
  static TraderReport? fromJson(Object? value) {
    final root = Json.from(value);
    if (root == null) return null;
    const known = ['scores', 'final_score', 'rule_score', 'trader_type', 'input_summary', 'account'];
    if (!known.any(root.raw.containsKey)) return null;
    return TraderReport(
      raw: root.raw,
      period: ReportPeriod.fromJson(root),
      input: InputSummary.fromJson(root),
      scores: TraderScores.fromJson(root),
      traderType: TraderType.fromJson(root.object('trader_type')),
      weakPoints: WeakPoints.fromJson(root.object('weak_points')),
      whatIf: mapValid(root.objects('what_if'), WhatIf.fromJson),
      narrative: TraderNarrative.fromJson(root.object('narrative')),
      warnings: ReportWarnings.fromJson(root),
      engine: EngineInfo.fromJson(root),
      fake: root.boolean('fake') ?? false,
    );
  }

  /// عدد الصفقات المغلقة (ذهب) يلي انحسبت
  int? get closedTrades => scores.rule?.trades ?? input.closedPositions;

  /// الدرجة النهائية محجوبة (أسعار ناقصة)
  bool get isWithheld {
    final f = scores.finalScore;
    return f?.status == 'withheld' || (scores.outcome?.status == 'withheld' && !(f?.isScored ?? false));
  }

  /// سبب الحجب (`prices_unavailable` غالبًا)
  String? get withheldReason => scores.finalScore?.reason ?? scores.outcome?.reason;

  /// ما في درجة لأنو الصفقات أقل من [kTraderMinTrades]
  bool get isInsufficientHistory {
    if (isWithheld || (scores.finalScore?.isScored ?? false)) return false;
    final trades = closedTrades;
    if (trades != null && trades < kTraderMinTrades) return true;
    final reason = scores.finalScore?.reason ?? scores.rule?.reason ?? '';
    return reason.startsWith('fewer than');
  }

  /// "منخفضة" لما الثقة low أو الصفقات أقل من [kTraderLowConfidenceBelow]
  bool get lowConfidence {
    final c = scores.rule?.confidence;
    if (c != null) return c == 'low';
    final trades = closedTrades;
    return trades != null && trades < kTraderLowConfidenceBelow;
  }
}

/// نسخة الحفظ عالجهاز: بلا الصفقات والشموع والبيانات الخام ([kTrimmedReportKeys])،
/// بلا معرّفات الصفقات بنقاط الضعف، و`other_symbols` بيصير عدد بس
/// (`other_symbols_count`). التقرير بينعرض من النسخة المقصوصة متل الأصل.
Map<String, Object?> trimReportJson(Map<String, Object?> report) {
  final out = <String, Object?>{
    for (final e in report.entries)
      if (!kTrimmedReportKeys.contains(e.key)) e.key: e.value,
  };
  final others = out['other_symbols'];
  if (others is List) {
    out.remove('other_symbols');
    out['other_symbols_count'] = others.length;
  }
  final weak = Json.from(out['weak_points']);
  if (weak != null) {
    out['weak_points'] = {
      ...weak.raw,
      'items': [
        for (final item in weak.objects('items'))
          {
            for (final e in item.raw.entries)
              if (e.key == 'evidence' && e.value is Map)
                e.key: {
                  for (final ev in (Json.from(e.value)!).raw.entries)
                    if (ev.key != 'trade_ids') ev.key: ev.value,
                }
              else
                e.key: e.value,
          },
      ],
    };
  }
  return out;
}

DateTime? _date(String? value) {
  if (value == null || value.isEmpty) return null;
  final parsed = DateTime.tryParse(value) ?? DateTime.tryParse(value.replaceAll('.', '-'));
  if (parsed == null) return null;
  return DateTime.utc(parsed.year, parsed.month, parsed.day);
}

String? _nonEmpty(String? v) => v == null || v.trim().isEmpty ? null : v.trim();

List<String> _strings(Object? value) => value is List
    ? [
        for (final v in value)
          if (v is String && v.isNotEmpty) v
      ]
    : const [];
