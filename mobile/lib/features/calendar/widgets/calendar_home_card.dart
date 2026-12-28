import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../l10n/app_localizations.dart';
import '../view_models/calendar_view_models.dart';
import 'calendar_labels.dart';

/// مدخل التقويم الوحيد: كرت صغير بالـ Home تحت كرت الذهب (نفس بنية كروت
/// الروابط بالتطبيق: أيقونة، عنوان، سطر، سهم). السطر = أقرب حدث دولار مرتفع
/// الأثر ("التالي: CPI m/m · الثلاثاء 15:30")، وإلا التلميح العام. خطأ أو تحميل
/// = التلميح (الكرت ما بيعرض حالة خطأ: الشاشة نفسها بتعرضها).
class CalendarHomeCard extends ConsumerWidget {
  const CalendarHomeCard({super.key, this.topSpacing = AppSpacing.sm});

  final double topSpacing;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final next = ref.watch(calendarNextEventProvider);
    final event = next.valueOrNull;
    final String line;
    if (event != null) {
      final local = event.displayDay();
      final now = ref.read(calendarClockProvider)().toLocal();
      final today = DateTime(now.year, now.month, now.day);
      final day = local == today ? l10n.calToday : l10n.weekdayName(local.weekday);
      line = l10n.calHomeNext(title: event.title, when: l10n.calDayHeader(weekday: day, date: eventTimeText(context, event)));
    } else if (next.hasValue) {
      line = l10n.calHomeNoneThisWeek;
    } else {
      line = l10n.calHomeHint;
    }

    return Padding(
      padding: EdgeInsets.only(top: topSpacing),
      child: AppCard(
        onTap: context.pushCalendar,
        semanticLabel: '${l10n.calTitle}. $line',
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
        child: ExcludeSemantics(
          child: Row(
            children: [
              Icon(Icons.event_note_outlined, size: AppSizes.iconMd, color: c.accent),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(l10n.calTitle, style: context.textTheme.titleSmall),
                    Text(line, style: context.textTheme.bodySmall),
                  ],
                ),
              ),
              Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3),
            ],
          ),
        ),
      ),
    );
  }
}
