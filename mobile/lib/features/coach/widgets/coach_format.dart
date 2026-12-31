import 'package:flutter/material.dart';

import '../../../core/format/western_digits.dart';
import '../../../core/format/formatters.dart';
import '../../../core/format/text_direction.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../l10n/app_localizations.dart';

/// أرقام وتواريخ بنص عربي: عزل من اليسار لليمين حتى الإشارة والترتيب ما ينقلبوا
String ltr(String text) => '\u2066$text\u2069';

// ── التواريخ (C1) ──────────────────────────────────────────
// تاريخ السيناريو تاريخي: بيضل UTC (متل ما صار)، بس بصيغة التطبيق ولغته
// (`formatShortDate` نفس شاشة المشتركين). أوقات الخادم الحقيقية (إنشاء الجلسة،
// انتهاؤها) بتوقيت الجهاز.

DateTime _utcDay(DateTime t) {
  final u = t.toUtc();
  return DateTime.utc(u.year, u.month, u.day);
}

/// تاريخ السيناريو (UTC) بصيغة التطبيق: "Mar 9, 2020"
String coachDate(BuildContext context, DateTime t) => westernDigits(MaterialLocalizations.of(context).formatShortDate(_utcDay(t)));

/// مدى السيناريو: "Mar 9, 2020 → Mar 27, 2020"؛ يوم واحد = تاريخ واحد بس.
/// السهم بيتبع اتجاه الشاشة (بالعربي ←)
String coachDateRange(BuildContext context, DateTime start, DateTime end) {
  final a = _utcDay(start);
  final b = _utcDay(end);
  if (a == b) return coachDate(context, start);
  final arrow = Directionality.of(context) == TextDirection.rtl ? '←' : '→';
  return '${coachDate(context, start)} $arrow ${coachDate(context, end)}';
}

/// عدد أيام السيناريو بقاعدة الجمع (EN 1 day / 19 days؛ AR يوم واحد / يومان / 3 أيام / 19 يومًا)
String coachDaysLabel(AppLocalizations l10n, double days) => l10n.dayCount(days.round() < 1 ? 1 : days.round());

/// وقت داخل السيناريو (UTC، تاريخي) بصيغة التطبيق: "Sep 12, 2022 14:00 UTC"
String coachScenarioTime(BuildContext context, DateTime t) {
  final u = t.toUtc();
  return '${coachDate(context, u)} ${ltr('${Formatters.clock(u)} UTC')}';
}

/// وقت حقيقي من الخادم (إنشاء / انتهاء الجلسة) بتوقيت الجهاز ولغة التطبيق
String coachLocalDateTime(BuildContext context, DateTime t) {
  final local = t.toLocal();
  return westernDigits('${MaterialLocalizations.of(context).formatShortDate(local)} ${ltr(Formatters.clock(local))}');
}

String coachMoney(double v) => '\$${Formatters.grouped(v, decimals: 2)}';

String coachSignedMoney(double v) => ltr('${v >= 0 ? '+' : '−'}\$${Formatters.grouped(v.abs(), decimals: 2)}');

String coachSignedPct(double v) => ltr('${v >= 0 ? '+' : '−'}${Formatters.trimZeros(v.abs().toStringAsFixed(2))}%');

String coachScoreText(double v) => Formatters.trimZeros(v.toStringAsFixed(1));

String coachLots(double v) => Formatters.trimZeros(v.toStringAsFixed(2));

/// ربح / خسارة منطوقة بكلمة (اللون مش المعنى الوحيد)
String coachPnlSpoken(AppLocalizations l10n, double v) {
  final amount = coachMoney(v.abs());
  if (v > 0) return l10n.coachProfitSpoken(amount);
  if (v < 0) return l10n.coachLossSpoken(amount);
  return l10n.coachFlatSpoken;
}

/// up / down بس للربح والخسارة (مع الإشارة + الكلمة)
Color coachPnlColor(AppColorTokens c, double v) => v > 0 ? c.up : (v < 0 ? c.down : c.fg2);

// ── قيم الخادم → كلمات (C1) ────────────────────────────────
// قيمة مش معروفة بتنعرض متل ما إجت بأول حرف كبير، أبدًا ما بتنحذف.

/// "stop_out" → "Stop out" (قيمة جديدة من الخادم لسّا ما إلها ترجمة)
String coachRawLabel(String raw) {
  final text = raw.replaceAll('_', ' ').trim();
  if (text.isEmpty) return raw;
  return text[0].toUpperCase() + text.substring(1);
}

String coachDifficulty(AppLocalizations l10n, String d) => switch (d) {
      'beginner' => l10n.coachBeginner,
      'intermediate' => l10n.coachIntermediate,
      'advanced' => l10n.coachAdvanced,
      _ => coachRawLabel(d),
    };

/// المستوى مش اتجاه: محايد / ذهبي (العلامة) / تحذير، نفس الوزن (ولا مرة up / down)
Color coachDifficultyColor(AppColorTokens c, String d) => switch (d) {
      'beginner' => c.fg2,
      'advanced' => c.warning,
      _ => c.accent,
    };

String coachAxis(AppLocalizations l10n, String axis) => switch (axis) {
      'risk' => l10n.coachAxisRisk,
      'execution' => l10n.coachAxisExecution,
      'discipline' => l10n.coachAxisDiscipline,
      'outcome' => l10n.coachAxisOutcome,
      _ => coachRawLabel(axis),
    };

String coachSide(AppLocalizations l10n, String side) => switch (side) {
      'buy' => l10n.coachBuy,
      'sell' => l10n.coachSell,
      _ => coachRawLabel(side),
    };

/// نوع الأمر (market / limit / stop)
String coachOrderType(AppLocalizations l10n, String type) => switch (type) {
      'market' => l10n.coachMarket,
      'limit' => l10n.coachLimit,
      'stop' => l10n.coachStopOrder,
      _ => coachRawLabel(type),
    };

/// سبب إغلاق الصفقة (النتيجة)
String coachExitReason(AppLocalizations l10n, String reason) => switch (reason) {
      'stop_loss' => l10n.coachExitStop,
      'take_profit' => l10n.coachExitTarget,
      'stop_out' => l10n.coachExitStopOut,
      'scenario_end' => l10n.coachExitEnd,
      'manual' => l10n.coachExitManual,
      _ => coachRawLabel(reason),
    };

/// حالة جلسة مش منتهية (active / abandoned)؛ المنتهية بتبيّن الدرجة
String coachSessionStatus(AppLocalizations l10n, String status) => switch (status) {
      'active' => l10n.coachStatusActive,
      'abandoned' => l10n.coachStatusAbandoned,
      _ => coachRawLabel(status),
    };

/// وسوم المهارات: الخادم بيبعتها بالعربي بس (`skills_ar`، بلا رمز ثابت). جدول
/// واحد من النص العربي الحرفي (backend/app/sim/scenarios.py) للمفتاح. وسم جديد
/// عالخادم بينعرض متل ما إجا لحد ما ينضاف هون.
Map<String, String Function(AppLocalizations)> get coachSkillTable => {
      'حجم الصفقة قبل الخبر': (l) => l.coachSkillPositionSizeNews,
      'وقف الخسارة': (l) => l.coachSkillStopLoss,
      'الصبر': (l) => l.coachSkillPatience,
      'التحجيم بالتقلب': (l) => l.coachSkillVolSizing,
      'الهامش': (l) => l.coachSkillMargin,
      'تحمّل التراجع': (l) => l.coachSkillDrawdown,
      'ملاحقة الترند': (l) => l.coachSkillChaseTrend,
      'تحريك الوقف': (l) => l.coachSkillTrailStop,
      'جني الأرباح': (l) => l.coachSkillTakeProfit,
      'الفجوات السعرية': (l) => l.coachSkillGaps,
      'الوقف على الأخبار': (l) => l.coachSkillNewsStops,
      'عدم الانتقام': (l) => l.coachSkillNoRevenge,
      'التداول حول الأخبار': (l) => l.coachSkillTradeNews,
      'نسبة العائد للمخاطرة': (l) => l.coachSkillRewardRisk,
      'الانضباط': (l) => l.coachSkillDiscipline,
      'تغيّر الاتجاه': (l) => l.coachSkillReversal,
      'قطع الخاسر': (l) => l.coachSkillCutLosers,
      'ترك الرابح': (l) => l.coachSkillLetWinners,
    };

String coachSkillLabel(AppLocalizations l10n, String raw) => coachSkillTable[raw.trim()]?.call(l10n) ?? raw;

/// عنوان قاعدة الدرجة من مفتاحها الثابت (`findings[].key`)؛ مفتاح جديد = العنوان
/// العربي متل ما إجا
String coachRuleTitle(AppLocalizations l10n, String key, String sent) => switch (key) {
      'stop_coverage' => l10n.coachRuleStopCoverage,
      'risk_per_trade' => l10n.coachRuleRiskPerTrade,
      'drawdown' => l10n.coachRuleDrawdown,
      'planned_rr' => l10n.coachRulePlannedRr,
      'exit_efficiency' => l10n.coachRuleExitEfficiency,
      'payoff' => l10n.coachRulePayoff,
      'entry_timing' => l10n.coachRuleEntryTiming,
      'stop_widened' => l10n.coachRuleStopWidened,
      'revenge' => l10n.coachRuleRevenge,
      'overtrading' => l10n.coachRuleOvertrading,
      'news' => l10n.coachRuleNews,
      'return' => l10n.coachRuleReturn,
      _ => sent,
    };

/// أخطاء الخادم المعروفة بلغة المستخدم، والباقي متل باقي التطبيق
String coachErrorText(AppLocalizations l10n, Object error) {
  if (error is ApiException) {
    final text = switch (error.code) {
      'insufficient_margin' => l10n.coachErrMargin,
      'invalid_lots' => l10n.coachErrLots,
      'invalid_price' => l10n.coachErrPrice,
      'invalid_stop_loss' => l10n.coachErrStop,
      'invalid_take_profit' => l10n.coachErrTarget,
      'not_available' => l10n.coachErrNotAvailable,
      'too_many_sessions' => l10n.coachErrTooMany,
      'finished' => l10n.coachErrFinished,
      _ => null,
    };
    if (text != null) return text;
  }
  return apiErrorText(l10n, error);
}

/// الميزة مطفية عالخادم: `SIM_COACH_ENABLED=false` → 503 `not_configured`
/// (backend `service.require_enabled`)، أو 404 من خادم ما فيه المسار
/// "إعادة كتابة التقرير": 429 (حد الطلبات) → سطر هادي بدل نص الخطأ العام
String coachReportErrorText(AppLocalizations l10n, Object error) =>
    error is ApiException && error.kind == ApiErrorKind.rateLimited
        ? l10n.coachReportLimited
        : coachErrorText(l10n, error);

bool coachIsOff(Object? error) =>
    error is ApiException && (error.kind == ApiErrorKind.notFound || (error.statusCode == 503 && error.code == 'not_configured'));

bool coachIsOffline(Object? error) => error is ApiException && error.isOffline;

/// نص حر من الخادم (عربي بالغالب): اتجاهه من أول حرف قوي (R7b2)
class CoachServerText extends StatelessWidget {
  const CoachServerText(this.text, {super.key, this.style, this.maxLines, this.overflow});

  final String text;
  final TextStyle? style;
  final int? maxLines;
  final TextOverflow? overflow;

  @override
  Widget build(BuildContext context) {
    final direction = textDirectionFor(text, Directionality.of(context));
    return Text(
      isolateNumbersForRtl(text, direction),
      style: style,
      maxLines: maxLines,
      overflow: overflow,
      textDirection: direction,
      textAlign: TextAlign.start,
      semanticsLabel: text,
    );
  }
}

/// شارة نص صغيرة بلون (المستوى، المهارات، الحالة)
class CoachPill extends StatelessWidget {
  const CoachPill({super.key, required this.text, required this.color});

  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: 2),
        decoration: BoxDecoration(
          color: color.withValues(alpha: 0.12),
          borderRadius: AppRadii.pillAll,
          border: Border.all(color: color.withValues(alpha: 0.35)),
        ),
        child: Text(text, style: context.textTheme.labelSmall!.copyWith(color: color)),
      );
}
