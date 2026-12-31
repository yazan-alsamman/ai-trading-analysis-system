import 'package:flutter/material.dart';

import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart' show westernDigits;
import '../data/report_file.dart';
import '../models/trader_report.dart';
import '../models/trader_report_failure.dart';

// ═══════════════════════════════════════════════════════════
// نصوص تقرير المتداول: كل مفتاح من المحرّك → نص مترجم
// ═══════════════════════════════════════════════════════════
//
// المفاتيح المعروفة (من ai-service/app/trader: config/narrative_v1.toml،
// weak_points.py، report_v3.schema.json) بـ l10n تحت `tr.<مجموعة>.<مفتاح>`.
// مفتاح جديد ما منعرفه = نص عام مترجم: ولا مرة crash، ولا مرة مفتاح إنجليزي
// خام قدّام المستخدم.

/// مدة "ما تعيد صفقة بعد خسارة" بالمحرّك (`no_trade_30min_after_loss`)
const int kWhatIfWaitMinutes = 30;

/// نسبة المخاطرة الثابتة بالمحرّك (`fixed_1pct_risk`)
const double kWhatIfRiskPct = 1;

/// اسم نمط المتداول (8 أنماط)؛ "Mixed / unclear profile" = مختلط؛ غيرو = نمط آخر
String traderTypeName(AppLocalizations l10n, String? type) {
  if (type == null) return l10n.trTypeOther;
  if (type.toLowerCase().startsWith('mixed')) return l10n.trTypeMixed;
  return l10n.engineText('tr.type.${type.toLowerCase()}') ?? l10n.trTypeOther;
}

String axisName(AppLocalizations l10n, String id) => l10n.engineText('tr.axis.$id') ?? l10n.trAxisOther;

String detectorName(AppLocalizations l10n, String id) => l10n.engineText('tr.detector.$id') ?? l10n.trDetectorOther;

String unclearReasonText(AppLocalizations l10n, String reason) => switch (reason) {
      'low_probability' => l10n.trUnclearLow,
      'out_of_distribution' => l10n.trUnclearOod,
      _ => l10n.trUnclearOther,
    };

String validationStatusText(AppLocalizations l10n, String status) => switch (status.trim().toLowerCase()) {
      'validated' => l10n.trValidated,
      'validated with caveat' => l10n.trValidatedCaveat,
      'experimental' => l10n.trExperimental,
      _ => l10n.trValidationOther,
    };

String? caveatText(AppLocalizations l10n, String? caveat) => switch (caveat?.trim().toLowerCase()) {
      null || '' => null,
      'low recall' => l10n.trCaveatLowRecall,
      'validation false-positive rate above target' => l10n.trCaveatFalsePositives,
      'not validated against the generator' => l10n.trCaveatNotValidated,
      _ => l10n.trCaveatOther,
    };

String issueText(AppLocalizations l10n, String code) => l10n.engineText('tr.issue.$code') ?? l10n.trIssueOther;

String fallbackText(AppLocalizations l10n, String? reason) => switch (reason) {
      null => l10n.trNarrativeTemplate,
      'no_key' || 'template_only' => l10n.trNarrativeTemplate,
      'timeout' || 'time_budget' => l10n.trFallbackTimeout,
      'llm_error' => l10n.trFallbackError,
      'rejected' || 'rejected_twice' => l10n.trFallbackRejected,
      _ => l10n.trNarrativeTemplate,
    };

/// مصدر نص الـ insufficient_evidence
String evidenceSourceText(AppLocalizations l10n, String source) => switch (source) {
      'profile' => l10n.trSourceProfile,
      'rules' => l10n.trSourceRules,
      'context' => l10n.trSourceContext,
      _ => l10n.trSourceOther,
    };

/// سبب عدم التقييم بكلام بسيط
String evidenceGapText(AppLocalizations l10n, EvidenceGap gap) => switch (gap) {
      EvidenceGap.prices => l10n.trGapPrices,
      EvidenceGap.days => l10n.trGapDays,
      EvidenceGap.trades => l10n.trGapTrades,
      EvidenceGap.spread => l10n.trGapSpread,
      EvidenceGap.clock => l10n.trGapClock,
      EvidenceGap.calendar => l10n.trGapCalendar,
      EvidenceGap.stop => l10n.trGapStop,
      EvidenceGap.currency => l10n.trGapCurrency,
      EvidenceGap.open => l10n.trGapOpen,
      EvidenceGap.data => l10n.trGapData,
    };

/// "سياق السوق: لم تتوفّر بيانات أسعار كافية لهذه الفترة."
String evidenceGroupText(AppLocalizations l10n, String source, List<EvidenceGap> gaps) =>
    l10n.trInsufficientGroup(evidenceSourceText(l10n, source), [for (final g in gaps) evidenceGapText(l10n, g)].join(l10n.trListSeparator));

/// سطر نطاق الثقة: النطاق، أو ليش تعذّر حسابه
String bandText(AppLocalizations l10n, FinalScore score) {
  final u = UnitText(l10n);
  if (score.hasBand) return l10n.trBand(scoreText(u, score.bandLow!), scoreText(u, score.bandHigh!));
  if (score.bandReason == kTooFewTradingDays) return l10n.trNoBandFewDays(u.iso('$kTraderMinBandDays'));
  return l10n.trNoBand;
}

/// المتغيّرات بنص النصيحة (`{session}`، `{weekday}`، `{risk_pct}`، `{minutes}`)
Map<String, String> _adviceArgs(AppLocalizations l10n, String adviceKey, String? segmentValue) {
  final u = UnitText(l10n);
  return {
    if (adviceKey == 'seg_session') 'session': l10n.engineText('tr.session.${segmentValue ?? ''}') ?? l10n.trSessionOther,
    if (adviceKey == 'seg_weekday') 'weekday': l10n.engineText('tr.weekday.${segmentValue ?? ''}') ?? l10n.trWeekdayOther,
    'risk_pct': u.percent(kWhatIfRiskPct),
    'minutes': u.iso('$kWhatIfWaitMinutes'),
  };
}

/// `rule_<f>` / `model_<f>` → الخاصية `<f>`
String? _feature(String adviceKey) {
  for (final prefix in const ['rule_', 'model_']) {
    if (adviceKey.startsWith(prefix)) return adviceKey.substring(prefix.length);
  }
  return null;
}

/// اسم نقطة الضعف / قاعدة الـ what-if
String adviceLabel(AppLocalizations l10n, String adviceKey, {String? segmentValue}) {
  final args = _adviceArgs(l10n, adviceKey, segmentValue);
  final feature = _feature(adviceKey);
  return (feature == null ? l10n.engineText('tr.label.$adviceKey', args) : l10n.engineText('tr.featureLabel.$feature', args)) ?? l10n.trWeakOther;
}

/// الخطوة المقترحة (null = ما في نص معروف)
String? adviceText(AppLocalizations l10n, String adviceKey, {String? segmentValue}) {
  final args = _adviceArgs(l10n, adviceKey, segmentValue);
  final feature = _feature(adviceKey);
  return feature == null ? l10n.engineText('tr.advice.$adviceKey', args) : l10n.engineText('tr.featureAdvice.$feature', args);
}

// ── أرقام ────────────────────────────────────────────────

/// درجة (0–100) بخانة عشرية وحدة بالأكتر، معزولة بالعربي
String scoreText(UnitText u, double v) => u.iso(Formatters.trimZeros(v.toStringAsFixed(1)));

/// حصة (0.42) → "42%"
String shareText(UnitText u, double share) => u.percent(double.parse((share * 100).toStringAsFixed(1)));

/// حصة بإشارة (−0.064 → "−6.4%")
String signedShareText(UnitText u, double share) => u.signedPercent(share * 100);

/// R بإشارة ("−0.42R")
String rText(UnitText u, double r) => u.iso('${r > 0 ? '+' : r < 0 ? '−' : ''}${Formatters.trimZeros(r.abs().toStringAsFixed(2))}R');

/// مبلغ بعملة الحساب (USD = "دولار" بالعربي). الإشارة "−" الحقيقية جوّا عزل الرقم
/// (LTR)، والرقم والوحدة بمسافة ما بتنكسر: "−103.91 دولار" ما بيتفرّق على سطرين.
String moneyText(UnitText u, double amount, String? currency, {bool signed = false}) =>
    u.money(amount, currency ?? 'USD', decimals: 2, signed: signed).replaceAll(' ', kNoBreakSpace);

/// مسافة ما بتنكسر (U+00A0) بين الرقم والوحدة
const String kNoBreakSpace = '\u00A0';

/// حجم ملف بالميغابايت ("1.2 MB")
String fileSizeText(UnitText u, int bytes) => u.megabytes(bytes / 1000000);

/// تاريخ (يوم UTC) بلغة التطبيق، بأرقام لاتينية دايمًا ([westernDigits])
String reportDate(BuildContext context, DateTime day) =>
    westernDigits(MaterialLocalizations.of(context).formatMediumDate(DateTime(day.year, day.month, day.day)));

/// "1 آذار – 30 تشرين الثاني"؛ نفس اليوم = تاريخ واحد؛ أو سطر "فترة غير معروفة"
String periodText(BuildContext context, DateTime? from, DateTime? to) {
  final l10n = AppLocalizations.of(context)!;
  if (from == null || to == null) return l10n.trPeriodUnknown;
  if (DateUtils.isSameDay(from, to)) return reportDate(context, from);
  return l10n.trPeriod(reportDate(context, from), reportDate(context, to));
}

// ── ألوان دلالية (من الثيم بس) ────────────────────────────

/// التقدير: A/B = لون الهوية (متل درجة المدرّب)، C = محايد، D = تحذير، E = خطر.
/// مش up / down: هدول للاتجاه بس.
Color gradeColor(AppColorTokens c, String? grade) => switch (grade) {
      'A' || 'B' => c.accent,
      'C' => c.fg2,
      'D' => c.warning,
      'E' => c.danger,
      _ => c.fg3,
    };

/// سطح ناعم بنفس معنى [gradeColor]
Color gradeSoftColor(AppColorTokens c, String? grade) => switch (grade) {
      'A' || 'B' => c.accentSoft,
      'D' => c.warningSoft,
      'E' => c.dangerSoft,
      _ => c.selected,
    };

/// شدّة مشكلة بيانات
Color severityColor(AppColorTokens c, String severity) => switch (severity) {
      'error' => c.danger,
      'warning' => c.warning,
      _ => c.info,
    };

/// ربح / خسارة (المبلغ بإشارة دايمًا جنب اللون)
Color pnlColor(AppColorTokens c, double v) => v > 0 ? c.up : (v < 0 ? c.down : c.fg2);

// ── أخطاء ────────────────────────────────────────────────

String failureTitle(AppLocalizations l10n, TraderReportFailure f) => switch (f.kind) {
      TraderFailureKind.offline => l10n.trErrOfflineTitle,
      TraderFailureKind.notConfigured || TraderFailureKind.traderUnavailable => l10n.trErrUnavailableTitle,
      TraderFailureKind.busy => l10n.trErrBusyTitle,
      TraderFailureKind.fileTooLarge || TraderFailureKind.unsupportedFile || TraderFailureKind.invalidRequest => l10n.trErrFileTitle,
      _ => l10n.trErrTitle,
    };

String failureMessage(AppLocalizations l10n, TraderReportFailure f) {
  final u = UnitText(l10n);
  return switch (f.kind) {
    TraderFailureKind.notConfigured => l10n.trErrNotConfigured,
    TraderFailureKind.invalidRequest => l10n.trErrInvalid,
    TraderFailureKind.fileTooLarge => l10n.trErrTooLarge(fileSizeText(u, kMaxReportBytes)),
    TraderFailureKind.unsupportedFile => l10n.trErrUnsupported,
    TraderFailureKind.busy => f.retryAfter == null || f.retryAfter! <= Duration.zero
        ? l10n.trErrBusy
        : l10n.trErrBusyWait(f.retryAfter!.inSeconds < 60 ? u.seconds(f.retryAfter!.inSeconds) : u.minutes((f.retryAfter!.inSeconds / 60).ceil())),
    TraderFailureKind.analysisTimeout => l10n.trErrAnalysisTimeout,
    TraderFailureKind.analysisFailed => l10n.trErrFailed,
    TraderFailureKind.traderUnavailable => l10n.trErrUnavailable,
    TraderFailureKind.unauthorized => l10n.trErrSession,
    TraderFailureKind.forbidden => l10n.trErrForbidden,
    TraderFailureKind.offline => l10n.trErrOffline,
    TraderFailureKind.timeout => l10n.trErrTimeout,
    TraderFailureKind.cancelled || TraderFailureKind.generic => l10n.trErrGeneric,
  };
}

String fileProblemText(AppLocalizations l10n, ReportFileProblem p) => switch (p) {
      ReportFileProblem.wrongType => l10n.trFileWrongType,
      ReportFileProblem.tooLarge => l10n.trErrTooLarge(fileSizeText(UnitText(l10n), kMaxReportBytes)),
      ReportFileProblem.notReport => l10n.trFileNotReport,
      ReportFileProblem.unreadable => l10n.trFileUnreadable,
    };

/// سطر القائمة: "68.8 · B" / "محجوبة" / "بلا درجة"
String summaryScoreText(AppLocalizations l10n, {double? score, String? grade, required bool withheld}) {
  final u = UnitText(l10n);
  if (withheld) return l10n.trWithheld;
  if (score == null) return l10n.trNoScore;
  return UnitText.join([scoreText(u, score), if (grade != null) l10n.trGrade(u.iso(grade))]);
}

/// الحد الأدنى للصفقات بالنص
String minTradesText(AppLocalizations l10n) => l10n.trNotScoredBody(UnitText(l10n).iso('$kTraderMinTrades'));

/// "ثقة منخفضة: أقل من 30…" (الرقم من [kTraderLowConfidenceBelow])
String lowConfidenceText(AppLocalizations l10n) => l10n.trConfidenceLow(UnitText(l10n).iso('$kTraderLowConfidenceBelow'));

/// نمط المتداول بدو [kTraderMinTrades] صفقة على الأقل
String typeInsufficientText(AppLocalizations l10n) => l10n.trTypeInsufficient(UnitText(l10n).iso('$kTraderMinTrades'));

/// نقاط الضعف بدها [kTraderMinTrades] صفقة على الأقل
String weakNotAssessedText(AppLocalizations l10n) => l10n.trWeakNotAssessed(UnitText(l10n).iso('$kTraderMinTrades'));
