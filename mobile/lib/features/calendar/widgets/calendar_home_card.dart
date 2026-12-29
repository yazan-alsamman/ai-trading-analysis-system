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
    Widget? nextLine;
    if (event != null) {
      final local = event.displayDay();
      final now = ref.read(calendarClockProvider)().toLocal();
      final today = DateTime(now.year, now.month, now.day);
      final day = local == today ? l10n.calToday : l10n.weekdayName(local.weekday);
      final when = l10n.calDayHeader(weekday: day, date: eventTimeText(context, event));
      line = l10n.calHomeNext(title: event.title, when: when);
      nextLine = CalendarNextLine(title: event.title, when: when);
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
                    nextLine ?? Text(line, style: context.textTheme.bodySmall),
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

/// "التالي: {الحدث} · {اليوم، الساعة}": بيتسع بسطر = متل ما هو. ما بيتسع =
/// اسم الحدث بس بيتقصّر (…) والوقت كامل. خط كبير لدرجة إن الوقت ما بيتسع جنب
/// الاسم = الاسم (سطرين أقصى) والوقت تحته. الساعة و"ص / م" ما بينفصلوا أبدًا
/// (مسافة غير قابلة للكسر بـ [calendarClock]).
class CalendarNextLine extends StatelessWidget {
  const CalendarNextLine({super.key, required this.title, required this.when});

  final String title;
  final String when;

  /// أقل عرض لاسم الحدث جنب الوقت (أقل من هيك = الوقت بسطر لحاله)
  static const double minTitleWidth = AppSpacing.huge + AppSpacing.xl;

  /// فاصل بقالب الترجمة مكان الاسم (حتى نعرف شو قبله وشو بعده)
  static const String _slot = '\u0000';

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final style = context.textTheme.bodySmall;
    final full = l10n.calHomeNext(title: title, when: when);
    final parts = l10n.calHomeNext(title: _slot, when: when).split(_slot);
    final prefix = parts.first.trimRight(), suffix = parts.length > 1 ? parts.last.trimLeft() : '';
    final scaler = MediaQuery.textScalerOf(context);
    final direction = Directionality.of(context);

    double widthOf(String text) {
      final painter = TextPainter(
        text: TextSpan(text: text, style: style),
        textDirection: direction,
        textScaler: scaler,
        maxLines: 1,
      )..layout();
      final width = painter.width;
      painter.dispose();
      return width;
    }

    return LayoutBuilder(builder: (context, constraints) {
      final max = constraints.maxWidth;
      if (widthOf(full) <= max) return Text(full, style: style, maxLines: 1);
      final gap = widthOf(' ');
      final fixed = widthOf(prefix) + widthOf(suffix) + gap * 2;
      if (max - fixed >= minTitleWidth) {
        return Row(
          children: [
            Text(prefix, style: style, maxLines: 1),
            SizedBox(width: gap),
            Flexible(child: Text(title, style: style, maxLines: 1, overflow: TextOverflow.ellipsis)),
            SizedBox(width: gap),
            Text(suffix, style: style, maxLines: 1),
          ],
        );
      }
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('$prefix $title', style: style, maxLines: 2, overflow: TextOverflow.ellipsis),
          Text(when, style: style),
        ],
      );
    });
  }
}
