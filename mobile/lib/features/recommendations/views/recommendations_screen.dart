import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/motion.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../view_models/recommendations_providers.dart';
import '../widgets/recommendation_card.dart';
import '../widgets/recommendations_section.dart';
import '../widgets/recommendations_text.dart';
import '../widgets/strategy_fits_block.dart';

/// MOBILE-08: «مقترحات لك» كاملة: سطر الشرح (الدرجة ترتيب من نتائج سابقة، مش
/// توقّع)، كل الاقتراحات، «استراتيجيات تناسب السوق الآن»، وNotAdviceNotice آخر شي.
class RecommendationsScreen extends ConsumerWidget {
  const RecommendationsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);
    final items = ref.watch(recommendationsProvider);

    final Widget list = items.when(
      skipLoadingOnRefresh: true,
      loading: () => SliverToBoxAdapter(
        child: LoadingRegion(
          child: Column(
            children: [
              for (var i = 0; i < 2; i++) ...[
                if (i > 0) const SizedBox(height: AppSpacing.sm),
                const Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card),
              ],
            ],
          ),
        ),
      ),
      error: (error, _) => SliverToBoxAdapter(
        child: RecommendationsInlineFailure(
          error: error,
          loadError: l10n.recoLoadError,
          onRetry: () => ref.invalidate(recommendationsProvider),
        ),
      ),
      data: (all) => all.isEmpty
          ? const SliverToBoxAdapter(child: RecommendationsEmptyCard(compact: false))
          : SliverList.builder(
              itemCount: all.length,
              itemBuilder: (context, i) => Padding(
                key: ValueKey('reco-${all[i].id}'),
                padding: EdgeInsets.only(top: i == 0 ? 0 : AppSpacing.sm),
                child: FadeRise(index: i, child: RecommendationCard(item: all[i])),
              ),
            ),
    );

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.recoTitle, back: const PageBackButton()),
            Expanded(
              child: RefreshIndicator(
                color: c.accent,
                onRefresh: () {
                  StrategyFitsBlock.refresh(ref);
                  return RecommendationsSection.refresh(ref);
                },
                child: CustomScrollView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  slivers: [
                    SliverPadding(
                      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, 0),
                      sliver: SliverToBoxAdapter(
                        child: AppCard(
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              ExcludeSemantics(child: Icon(Icons.info_outline_rounded, size: AppSizes.iconMd, color: c.accent)),
                              const SizedBox(width: AppSpacing.sm),
                              Expanded(child: Text(l10n.recoIntro, style: context.textTheme.bodyMedium)),
                            ],
                          ),
                        ),
                      ),
                    ),
                    SliverPadding(padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, 0), sliver: list),
                    SliverPadding(
                      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xl, gutter, 0),
                      sliver: const SliverToBoxAdapter(child: StrategyFitsBlock()),
                    ),
                    SliverPadding(
                      padding: EdgeInsets.fromLTRB(gutter, AppSpacing.lg, gutter, AppSpacing.xxl),
                      sliver: const SliverToBoxAdapter(child: NotAdviceNotice()),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}
