import 'package:flutter/material.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../l10n/app_localizations.dart';
import '../models/ai_setup_stats.dart';

/// MOBILE-AI-STATS: شرح نسبة الإصابة وحدّ الثقة 95% (Wilson)، وإنو الأرقام من
/// الخادم لكل الفترة، و"ليست نصيحة". نفس شكل sheets التطبيق (pre_release_help_sheet).
Future<void> showAiHitRateHelpSheet(BuildContext context) => showModalBottomSheet<void>(
      context: context,
      useRootNavigator: true,
      useSafeArea: true,
      isScrollControlled: true,
      showDragHandle: true,
      sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (_) => const AiHitRateHelpSheet(),
    );

class AiHitRateHelpSheet extends StatelessWidget {
  const AiHitRateHelpSheet({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final unit = UnitText(l10n);
    final confidence = unit.percent(95);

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
                child: Semantics(
                  header: true,
                  child: Text(l10n.aiHitRateHelpTitle, style: context.textTheme.titleMedium),
                ),
              ),
              IconButton(
                tooltip: MaterialLocalizations.of(context).closeButtonTooltip,
                onPressed: () => Navigator.of(context).pop(),
                style: IconButton.styleFrom(minimumSize: const Size.square(AppSizes.minTap)),
                icon: const Icon(Icons.close_rounded),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.sm),
          line(Icons.track_changes_rounded, l10n.aiHitRateHelpRate),
          line(Icons.verified_outlined, l10n.aiHitRateHelpLower(confidence)),
          line(Icons.stacked_bar_chart_rounded, l10n.aiHitRateHelpSample(unit.iso('${AiSetupStats.smallSample}'))),
          line(Icons.cloud_outlined, l10n.aiHitRateHelpServer),
          const SizedBox(height: AppSpacing.xs),
          const NotAdviceNotice(),
        ],
      ),
    );
  }
}
