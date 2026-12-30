import 'package:flutter/material.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../l10n/app_localizations.dart';

/// كرت أداة "فحص توصية" بتبويب Assistant، جنب تحليل صورة الشارت وبنفس شكل
/// كرته (سطح الكرت، زوايا البطل، دائرة الأيقونة). الكرت كله زر واحد.
class SignalDetectorToolCard extends StatelessWidget {
  const SignalDetectorToolCard({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    void open() {
      AppHaptics.selection();
      context.pushSignalCheck();
    }

    return Semantics(
      onTap: open,
      button: true,
      label: '${l10n.sdToolTitle}. ${l10n.sdToolHint}',
      hint: l10n.sdOpenHint,
      excludeSemantics: true,
      child: Material(
        color: c.card,
        shape: RoundedRectangleBorder(borderRadius: AppRadii.heroCard, side: BorderSide(color: c.hairline)),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: open,
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: AppSizes.minTap),
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.md),
              child: Row(
                children: [
                  Container(
                    width: AppSizes.minTap,
                    height: AppSizes.minTap,
                    decoration: BoxDecoration(color: c.forecastSoft, shape: BoxShape.circle),
                    child: Icon(Icons.fact_check_outlined, color: c.forecast, size: AppSizes.iconLg),
                  ),
                  const SizedBox(width: AppSpacing.sm),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(l10n.sdToolTitle, style: context.textTheme.titleSmall),
                        const SizedBox(height: AppSpacing.xxs),
                        Text(l10n.sdToolHint, style: context.textTheme.bodyMedium),
                      ],
                    ),
                  ),
                  const SizedBox(width: AppSpacing.xs),
                  Icon(Icons.chevron_right_rounded, color: c.fg3, textDirection: Directionality.of(context)),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
