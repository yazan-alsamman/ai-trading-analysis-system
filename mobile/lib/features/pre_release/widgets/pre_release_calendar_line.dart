import 'package:flutter/material.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../l10n/app_localizations.dart';
import '../models/pre_release_models.dart';
import 'pre_release_labels.dart';

/// جمل المدى لسطر التقويم (العرض والقارئ الصوتي)؛ فاضية = ولا رقم
List<String> preReleaseRowTexts(BuildContext context, PreReleaseCluster cluster) {
  final range = preReleaseRangeText(context, cluster);
  if (range == null) return const [];
  return [range, if (cluster.isProvisional) AppLocalizations.of(context)!.preRelProvisional];
}

/// المدى المتوقع جوّا سطر الخبر بالتقويم (نفس أرقام تنبيه الـ Home)
class PreReleaseCalendarLine extends StatelessWidget {
  const PreReleaseCalendarLine(this.cluster, {super.key});

  final PreReleaseCluster cluster;

  @override
  Widget build(BuildContext context) {
    final texts = preReleaseRowTexts(context, cluster);
    if (texts.isEmpty) return const SizedBox.shrink();
    final c = context.colors;
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.xxs),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.warning_amber_rounded, size: AppSizes.iconSm, color: c.warning),
          const SizedBox(width: AppSpacing.xxs),
          Expanded(
            child: Text(texts.join(' '), style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
          ),
        ],
      ),
    );
  }
}

/// آخر قائمة التقويم، بس لما في سطر عليه مدى: بلا اتجاه + ليست نصيحة
class PreReleaseCalendarNote extends StatelessWidget {
  const PreReleaseCalendarNote({super.key});

  @override
  Widget build(BuildContext context) => Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            AppLocalizations.of(context)!.preRelDirectionExplain,
            style: context.textTheme.bodySmall!.copyWith(color: context.colors.fg2),
          ),
          const SizedBox(height: AppSpacing.xs),
          const NotAdviceNotice(),
        ],
      );
}
