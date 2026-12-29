import 'package:flutter/material.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../l10n/app_localizations.dart';
import '../../pre_release/models/pre_release_models.dart';
import '../../pre_release/widgets/pre_release_calendar_line.dart';
import '../models/calendar_models.dart';
import 'calendar_labels.dart';

/// سطر حدث بقائمة اليوم: الوقت · العملة · الأثر، العنوان، والأرقام (الفعلي /
/// المتوقع / السابق) + فوق / تحت المتوقع. عقدة وحدة للقارئ الصوتي.
class CalendarEventRow extends StatelessWidget {
  const CalendarEventRow({super.key, required this.event, required this.onTap, this.preRelease});

  final EconomicEvent event;
  final VoidCallback onTap;

  /// مدى الذهب المتوقع بعد هالخبر (إذا في)
  final PreReleaseCluster? preRelease;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final figures = figureTexts(l10n, event);
    final outcome = event.outcome;
    final meta = context.textTheme.labelMedium!.copyWith(color: c.fg2);

    return Semantics(
      container: true,
      button: true,
      label: stripBidiIsolates([
        eventSpoken(context, event),
        if (preRelease case final cluster?) ...preReleaseRowTexts(context, cluster),
      ].join('. ')),
      hint: l10n.calOpenEventHint,
      excludeSemantics: true,
      onTap: onTap,
      child: InkWell(
        onTap: onTap,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: AppSizes.minTap),
          child: Padding(
            padding: const EdgeInsetsDirectional.fromSTEB(AppSpacing.md, AppSpacing.sm, AppSpacing.xs, AppSpacing.sm),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Wrap(
                        spacing: AppSpacing.xs,
                        runSpacing: AppSpacing.xxs,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          Text(eventTimeText(context, event), style: context.textTheme.labelLarge!.copyWith(color: c.fg)),
                          Text(event.currency, style: meta),
                          ImpactChip(event.impact),
                        ],
                      ),
                      const SizedBox(height: AppSpacing.xxs),
                      Text(event.title, style: context.textTheme.titleSmall),
                      if (figures.isNotEmpty) ...[
                        const SizedBox(height: AppSpacing.xxs),
                        Text(UnitText.join(figures), style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
                      ],
                      if (outcome != null) ...[
                        const SizedBox(height: AppSpacing.xxs),
                        OutcomeTag(outcome),
                      ],
                      if (preRelease case final cluster?) PreReleaseCalendarLine(cluster),
                    ],
                  ),
                ),
                Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
