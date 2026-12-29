import 'package:flutter/material.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../l10n/app_localizations.dart';
import '../../coach/widgets/coach_format.dart' show CoachPill;
import '../models/calendar_models.dart';

// نصوص وألوان التقويم المشتركة بين القائمة والتفاصيل وكرت الـ Home.

String impactLabel(AppLocalizations l10n, EventImpact impact) => switch (impact) {
      EventImpact.high => l10n.calImpactHigh,
      EventImpact.medium => l10n.calImpactMedium,
      EventImpact.low => l10n.calImpactLow,
      EventImpact.holiday => l10n.calImpactHoliday,
    };

/// لون الأثر من الثيم: مرتفع = برتقالي التنبيه، متوسط = تحذير، منخفض = محايد،
/// عطلة = معلومة. (ولا مرة up/down: هدول لاتجاه السعر بس)
/// للقارئ الصوتي: "أثر مرتفع"؛ العطلة = "عطلة" بس (مش "أثر عطلة")
String impactSpoken(AppLocalizations l10n, EventImpact impact) =>
    impact == EventImpact.holiday ? l10n.calImpactHoliday : l10n.calImpactSpoken(impactLabel(l10n, impact));

Color impactColor(AppColorTokens c, EventImpact impact) => switch (impact) {
      EventImpact.high => c.danger,
      EventImpact.medium => c.warning,
      EventImpact.low => c.fg2,
      EventImpact.holiday => c.info,
    };

/// شارة الأثر (نفس شكل الشارات بالمدرّب وتقرير المتداول)
class ImpactChip extends StatelessWidget {
  const ImpactChip(this.impact, {super.key});

  final EventImpact impact;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return Semantics(
      label: impactSpoken(l10n, impact),
      excludeSemantics: true,
      child: CoachPill(text: impactLabel(l10n, impact), color: impactColor(context.colors, impact)),
    );
  }
}

/// الأرقام دايمًا لاتينية بالتطبيق (متل Formatters): MaterialLocalizations
/// بالعربي بيكتب التاريخ بأرقام هندية (٢٨)، فمنرجّعها 0–9. أسماء الأشهر بتضل
/// من لغة الهاتف.
String westernDigits(String text) => text.replaceAllMapped(
      RegExp('[\u0660-\u0669\u06F0-\u06F9]'),
      (m) {
        final code = m[0]!.codeUnitAt(0);
        return String.fromCharCode(0x30 + code - (code >= 0x06F0 ? 0x06F0 : 0x0660));
      },
    );

/// ساعة محلية بصيغة الهاتف (12 / 24)، بأرقام لاتينية
String calendarClock(BuildContext context, DateTime utc) => keepClockTogether(westernDigits(MaterialLocalizations.of(context).formatTimeOfDay(
      TimeOfDay.fromDateTime(utc.toLocal()),
      alwaysUse24HourFormat: MediaQuery.alwaysUse24HourFormatOf(context),
    )));

/// مسافة الساعة غير قابلة للكسر: "10:00 م" / "10:00 PM" ما بتنقسم على سطرين
String keepClockTogether(String clock) => clock.replaceAll(RegExp(r'\s'), kClockSpace);

/// مسافة غير قابلة للكسر (بين الرقم و "ص" / "م")
const String kClockSpace = '\u00A0';

/// يوم وشهر بأرقام لاتينية ("28 ديسمبر" / "Dec 28")
String calendarShortDate(BuildContext context, DateTime day) =>
    westernDigits(MaterialLocalizations.of(context).formatShortMonthDay(day));

/// اليوم مرة وحدة + التاريخ: "الاثنين، 28 ديسمبر" / "Monday, Dec 28"
String calendarDayWithDate(BuildContext context, DateTime day) =>
    AppLocalizations.of(context)!.calDayHeader(weekday: AppLocalizations.of(context)!.weekdayName(day.weekday), date: calendarShortDate(context, day));

/// "حُدّث …" بسجل التحديثات: الساعة بنفس اليوم، وإلا التاريخ + الساعة (بأرقام لاتينية)
String calendarUpdatedAt(BuildContext context, DateTime utc, DateTime now) {
  final local = utc.toLocal(), today = now.toLocal();
  final sameDay = local.year == today.year && local.month == today.month && local.day == today.day;
  final clock = calendarClock(context, utc);
  return sameDay ? clock : '${calendarShortDate(context, local)} $clock';
}

/// الوقت المحلي، أو تسمية المصدر للحدث بلا وقت دقيق
String eventTimeText(BuildContext context, EconomicEvent event) {
  final at = event.scheduledAt;
  if (at != null) return calendarClock(context, at);
  final l10n = AppLocalizations.of(context)!;
  final label = event.timeLabel;
  return switch (label?.toLowerCase()) {
    'all day' => l10n.calAllDay,
    'tentative' => l10n.calTentative,
    null || '' => l10n.calNoTime,
    // تسمية تانية من المصدر ("Day 1"...): متل ما هي، متل العنوان
    _ => label!,
  };
}

/// عنوان يوم: اليوم / غدًا / أمس، وإلا "الاثنين، 28 كانون الأول"
String dayTitle(BuildContext context, DateTime day, DateTime today) {
  final l10n = AppLocalizations.of(context)!;
  final diff = DateTime.utc(day.year, day.month, day.day).difference(DateTime.utc(today.year, today.month, today.day)).inDays;
  final date = calendarShortDate(context, day);
  final name = switch (diff) {
    0 => l10n.calToday,
    1 => l10n.calTomorrow,
    -1 => l10n.calYesterday,
    _ => l10n.weekdayName(day.weekday),
  };
  return l10n.calDayHeader(weekday: name, date: date);
}

/// موعد الحدث (التفاصيل، سجل التحديثات): "الاثنين، 28 ديسمبر · 5:30 م" - اليوم
/// مرة وحدة، والأرقام لاتينية
String eventDateTime(BuildContext context, EconomicEvent event) =>
    UnitText.join([calendarDayWithDate(context, event.displayDay()), eventTimeText(context, event)]);

/// "الفعلي 0.3%"، "المتوقع 0.2%"، "السابق 0.4%" (الموجود بس؛ الرقم معزول بالعربي)
List<String> figureTexts(AppLocalizations l10n, EconomicEvent event) {
  final unit = UnitText(l10n);
  return [
    if (event.actual case final v?) l10n.calActualValue(unit.iso(v)),
    if (event.forecast case final v?) l10n.calForecastValue(unit.iso(v)),
    if (event.previous case final v?) l10n.calPreviousValue(unit.iso(v)),
  ];
}

String outcomeLabel(AppLocalizations l10n, ReleaseOutcome outcome) => switch (outcome) {
      ReleaseOutcome.above => l10n.calAboveForecast,
      ReleaseOutcome.below => l10n.calBelowForecast,
      ReleaseOutcome.inLine => l10n.calInLine,
    };

/// فوق / تحت / مطابق للمتوقع: لون محايد + سهم + كلمة (مش حكم جيد / سيئ)
class OutcomeTag extends StatelessWidget {
  const OutcomeTag(this.outcome, {super.key});

  final ReleaseOutcome outcome;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final icon = switch (outcome) {
      ReleaseOutcome.above => Icons.arrow_upward_rounded,
      ReleaseOutcome.below => Icons.arrow_downward_rounded,
      ReleaseOutcome.inLine => Icons.drag_handle_rounded,
    };
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        ExcludeSemantics(child: Icon(icon, size: AppSizes.iconSm, color: c.fg2)),
        const SizedBox(width: AppSpacing.xxs),
        Flexible(child: Text(outcomeLabel(l10n, outcome), style: context.textTheme.labelMedium!.copyWith(color: c.fg2))),
      ],
    );
  }
}

/// كل الحدث بجملة وحدة للقارئ الصوتي (بلا علامات العزل)
String eventSpoken(BuildContext context, EconomicEvent event) {
  final l10n = AppLocalizations.of(context)!;
  return stripBidiIsolates([
    eventTimeText(context, event),
    event.currency,
    impactSpoken(l10n, event.impact),
    event.title,
    ...figureTexts(l10n, event),
    if (event.outcome case final o?) outcomeLabel(l10n, o),
  ].join(', '));
}
