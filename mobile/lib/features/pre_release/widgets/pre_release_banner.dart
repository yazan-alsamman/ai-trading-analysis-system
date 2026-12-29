import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../l10n/app_localizations.dart';
import '../data/pre_release_repository.dart';
import '../view_models/pre_release_view_model.dart';
import 'pre_release_help_sheet.dart';
import 'pre_release_labels.dart';

/// MOBILE-PRE-RELEASE: تنبيه بالـ Home تحت الرسم وفوق كرت الحركة المتوقعة، بس
/// لما في خبر دولار قوي خلال ساعات وإلو أرقام. غير هيك (مطفي عالخادم، مش جاهز،
/// خطأ، ما في خبر قريب) = ولا بكسل. الضغط بيفتح الشرح.
class PreReleaseBanner extends ConsumerWidget {
  const PreReleaseBanner({super.key, this.topSpacing = AppSpacing.sm});

  final double topSpacing;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final ranges = watchPreRelease(context, ref);
    final cluster = ranges?.near(ref.watch(preReleaseClockProvider)().toUtc());
    final range = cluster == null ? null : preReleaseRangeText(context, cluster);
    if (ranges == null || cluster == null || range == null) return const SizedBox.shrink();

    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final small = context.textTheme.bodySmall!.copyWith(color: c.fg2);
    final when = preReleaseWhen(context, cluster);
    final notes = [l10n.preRelNoDirection, if (cluster.isProvisional) l10n.preRelProvisional];

    return Padding(
      padding: EdgeInsets.only(top: topSpacing),
      child: AppCard(
        onTap: () => showPreReleaseHelpSheet(context, cluster: cluster, label: ranges.label),
        semanticLabel: stripBidiIsolates([when, range, ...notes, l10n.volHowToRead].join(' ')),
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
        child: ExcludeSemantics(
          child: Row(
            children: [
              Icon(Icons.warning_amber_rounded, size: AppSizes.iconMd, color: c.warning),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text(when, style: context.textTheme.titleSmall),
                    const SizedBox(height: AppSpacing.xxs),
                    Text(range, style: context.textTheme.bodyMedium),
                    const SizedBox(height: AppSpacing.xxs),
                    Text(notes.join(' '), style: small),
                  ],
                ),
              ),
              const SizedBox(width: AppSpacing.xs),
              Icon(Icons.info_outline_rounded, size: AppSizes.iconMd, color: c.fg3),
            ],
          ),
        ),
      ),
    );
  }
}
