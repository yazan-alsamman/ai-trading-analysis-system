import 'package:flutter/material.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../l10n/app_localizations.dart';

/// مدخل "تحليل صفقاتي" بتبويب Signals: نفس بنية وشكل `CoachLink` بالضبط
/// (أيقونة، عنوان، تلميح، سهم)، أخوه بنفس المكان.
class TraderReportLink extends StatelessWidget {
  const TraderReportLink({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return AppCard(
      onTap: context.pushMyTrades,
      semanticLabel: l10n.trLinkOpen,
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: Row(
        children: [
          ExcludeSemantics(child: Icon(Icons.fact_check_outlined, size: AppSizes.iconMd, color: c.accent)),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(l10n.trTitle, style: context.textTheme.titleSmall),
                Text(l10n.trLinkHint, style: context.textTheme.bodySmall),
              ],
            ),
          ),
          ExcludeSemantics(child: Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3)),
        ],
      ),
    );
  }
}
