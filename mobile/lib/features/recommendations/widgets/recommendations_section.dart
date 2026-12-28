import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../../strategy_lab/widgets/strategy_lab_widgets.dart';
import '../view_models/recommendations_providers.dart';
import 'recommendation_card.dart';
import 'recommendations_text.dart';

/// MOBILE-08: قسم «مقترحات لك» أول تبويب Signals: أعلى [previewCount] اقتراحات (كروت مختصرة) +
/// "عرض الكل" (الشاشة الكاملة فيها كمان «استراتيجيات تناسب السوق الآن»). فاضي =
/// كرت صغير بيشرح من وين بتجي المقترحات. فشل = بقسمه (ولا مرة أحمر لبلا اتصال / 503).
class RecommendationsSection extends ConsumerWidget {
  const RecommendationsSection({super.key});

  /// كم كرت بالتبويب
  static const int previewCount = 3;

  /// السحب للتحديث بالتبويب (الفشل بيضل بالقسم)
  static Future<void> refresh(WidgetRef ref) =>
      ref.refresh(recommendationsProvider.future).then<void>((_) {}, onError: (Object _) {});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final items = ref.watch(recommendationsProvider);

    final body = items.when(
      skipLoadingOnRefresh: true,
      loading: () => const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card)),
      error: (error, _) => RecommendationsInlineFailure(
        error: error,
        loadError: l10n.recoLoadError,
        onRetry: () => ref.invalidate(recommendationsProvider),
      ),
      data: (list) => list.isEmpty
          ? const RecommendationsEmptyCard()
          : Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                for (final (i, item) in list.take(previewCount).indexed) ...[
                  if (i > 0) const SizedBox(height: AppSpacing.sm),
                  RecommendationCard(key: ValueKey('reco-${item.id}'), item: item, compact: true),
                ],
                Align(
                  alignment: AlignmentDirectional.centerStart,
                  child: AppButton.ghost(
                    key: const ValueKey('reco-see-all'),
                    label: l10n.recoSeeAll('${list.length}'),
                    trailingIcon: Icons.chevron_right_rounded,
                    compact: true,
                    onPressed: context.pushRecommendations,
                  ),
                ),
              ],
            ),
    );

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [LabSectionTitle(l10n.recoTitle), body],
    );
  }
}

/// كيف تجي المقترحات: متابعة فرص الذهب + تفعيل استراتيجيات. [compact] = بالتبويب
/// (مع رابط «استراتيجيات تناسب السوق الآن»).
class RecommendationsEmptyCard extends StatelessWidget {
  const RecommendationsEmptyCard({super.key, this.compact = true});

  final bool compact;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return AppCard(
      key: const ValueKey('reco-empty'),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ExcludeSemantics(child: Icon(Icons.lightbulb_outline_rounded, size: AppSizes.iconMd, color: c.accent)),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(l10n.recoEmptyTitle, style: context.textTheme.titleSmall),
                    const SizedBox(height: AppSpacing.xxs),
                    Text(l10n.recoEmptyBody(l10n.aiFollowGold, l10n.ssActivate), style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.xs),
          Wrap(
            spacing: AppSpacing.xs,
            children: [
              AppButton.ghost(label: l10n.labOpen, trailingIcon: Icons.chevron_right_rounded, compact: true, onPressed: context.pushStrategyLab),
              if (compact)
                AppButton.ghost(
                  key: const ValueKey('reco-empty-fits'),
                  label: l10n.recoFitTitle,
                  trailingIcon: Icons.chevron_right_rounded,
                  compact: true,
                  onPressed: context.pushRecommendations,
                ),
            ],
          ),
        ],
      ),
    );
  }
}
