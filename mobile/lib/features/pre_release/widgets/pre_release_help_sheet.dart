import 'package:flutter/material.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../l10n/app_localizations.dart';
import '../../volatility/widgets/volatility_parts.dart' show MoveBandLegend;
import '../models/pre_release_models.dart';
import 'pre_release_labels.dart';

/// شرح التنبيه: الأرقام التلاتة، معناها، الأخبار يلي بتصدر سوا، وصف الخادم
/// ([label])، وملاحظة "ليست نصيحة". نفس شكل sheets التطبيق.
Future<void> showPreReleaseHelpSheet(
  BuildContext context, {
  required PreReleaseCluster cluster,
  required String label,
}) =>
    showModalBottomSheet<void>(
      context: context,
      useRootNavigator: true,
      useSafeArea: true,
      isScrollControlled: true,
      showDragHandle: true,
      sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (_) => PreReleaseHelpSheet(cluster: cluster, label: label),
    );

class PreReleaseHelpSheet extends StatelessWidget {
  const PreReleaseHelpSheet({super.key, required this.cluster, required this.label});

  final PreReleaseCluster cluster;
  final String label;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final unit = UnitText(l10n);
    final small = context.textTheme.bodySmall!.copyWith(color: c.fg2);

    Widget line(IconData icon, String text) => Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.sm),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ExcludeSemantics(child: Icon(icon, size: AppSizes.iconMd, color: c.fg2)),
              const SizedBox(width: AppSpacing.sm),
              Expanded(child: Text(text, style: context.textTheme.bodyMedium)),
            ],
          ),
        );

    return SingleChildScrollView(
      padding: const EdgeInsets.fromLTRB(AppSpacing.lg, 0, AppSpacing.lg, AppSpacing.lg),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        mainAxisSize: MainAxisSize.min,
        children: [
          Row(
            children: [
              Expanded(
                child: Semantics(header: true, child: Text(l10n.preRelTitle, style: context.textTheme.titleMedium)),
              ),
              IconButton(
                tooltip: MaterialLocalizations.of(context).closeButtonTooltip,
                onPressed: () => Navigator.of(context).pop(),
                style: IconButton.styleFrom(minimumSize: const Size.square(AppSizes.minTap)),
                icon: const Icon(Icons.close_rounded),
              ),
            ],
          ),
          Text(preReleaseWhen(context, cluster), style: small),
          if (cluster.range case final range?) ...[
            const SizedBox(height: AppSpacing.sm),
            MoveBandLegend(range: range),
          ],
          const SizedBox(height: AppSpacing.md),
          if (cluster.events.length > 1)
            // كل خبر بسطر (الـ "m/m" ما بينقسم على سطرين)
            line(Icons.event_note_outlined, l10n.preRelTogether(cluster.events.map(unit.iso).join('\n'))),
          line(Icons.straighten_rounded, l10n.preRelRangeExplain),
          line(Icons.width_normal_outlined, l10n.preRelBandExplain),
          line(Icons.swap_vert_rounded, l10n.preRelDirectionExplain),
          if (cluster.isProvisional) line(Icons.update_rounded, l10n.preRelProvisionalExplain),
          if (label.isNotEmpty) ...[
            Text(l10n.preRelServerLabel, style: small),
            const SizedBox(height: AppSpacing.xxs),
            // نص الخادم إنجليزي دايمًا: اتجاهه LTR حتى بالعربي
            Text(label, style: small, textDirection: TextDirection.ltr),
            const SizedBox(height: AppSpacing.md),
          ],
          const NotAdviceNotice(),
        ],
      ),
    );
  }
}
