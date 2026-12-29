import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/motion.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../models/strategy_signals_failure.dart';
import '../view_models/strategy_signals_view_model.dart';
import '../widgets/live_signal_card.dart';
import '../widgets/strategy_signals_text.dart';

/// MOBILE-07: «إشارات استراتيجياتي» - إشارات التفعيلات الفعّالة (الأحدث أول،
/// صفحات 20 + "عرض المزيد")، ولكل وحدة خطتها إذا في. [highlightSignalId] = الإشارة
/// من الإشعار (`screen = signal`): بتتميّز وبتنعرض إذا بأول صفحة.
class StrategySignalsScreen extends ConsumerStatefulWidget {
  const StrategySignalsScreen({super.key, this.highlightSignalId, this.fromRecommendations = false});

  final String? highlightSignalId;

  /// MOBILE-08: الإشارة من كرت «مقترحات لك» (مش من إشعار): نص التمييز بيتغيّر
  final bool fromRecommendations;

  @override
  ConsumerState<StrategySignalsScreen> createState() => _StrategySignalsScreenState();
}

class _StrategySignalsScreenState extends ConsumerState<StrategySignalsScreen> {
  final GlobalKey _highlightKey = GlobalKey();
  bool _scrolled = false;

  Future<void> _refresh() async {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    try {
      await ref.read(strategySignalsViewModelProvider.notifier).refresh();
    } catch (error) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(
          content: Text(strategySignalsFailureFrom(error).isOffline ? l10n.ssRefreshOffline : l10n.ssRefreshFailed),
        ));
    }
  }

  /// مرة وحدة: الإشارة من الإشعار بتنعرض (إذا محمّلة)
  void _scrollToHighlight() {
    if (_scrolled) return;
    _scrolled = true;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final target = _highlightKey.currentContext;
      if (target == null || !mounted) return;
      Scrollable.ensureVisible(
        target,
        alignment: 0.1,
        duration: context.reduceMotion ? Duration.zero : const Duration(milliseconds: 300),
        curve: Curves.easeOutCubic,
      );
    });
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final gutter = AppSpacing.gutter(context);
    final signals = ref.watch(strategySignalsViewModelProvider);
    final highlight = widget.highlightSignalId;

    final body = signals.when(
      skipLoadingOnRefresh: true,
      loading: () => LoadingRegion(
        child: ListView(
          padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, 0),
          children: [
            for (var i = 0; i < 3; i++) ...[
              if (i > 0) const SizedBox(height: AppSpacing.sm),
              const Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card),
            ],
          ],
        ),
      ),
      error: (error, _) => Center(
        child: SingleChildScrollView(
          padding: EdgeInsets.symmetric(horizontal: gutter),
          child: StrategySignalsFailureView(
            error: error,
            loadError: l10n.ssSignalsLoadError,
            onRetry: () => ref.invalidate(strategySignalsViewModelProvider),
          ),
        ),
      ),
      data: (state) {
        final found = highlight != null && state.items.any((s) => s.id == highlight);
        if (found) _scrollToHighlight();
        return RefreshIndicator(
          onRefresh: _refresh,
          color: c.accent,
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
                        ExcludeSemantics(child: Icon(Icons.notifications_none_rounded, size: AppSizes.iconMd, color: c.accent)),
                        const SizedBox(width: AppSpacing.sm),
                        Expanded(child: Text(l10n.ssSignalsIntro, style: context.textTheme.bodyMedium)),
                      ],
                    ),
                  ),
                ),
              ),
              if (highlight != null && !found)
                SliverPadding(
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.sm, gutter, 0),
                  sliver: SliverToBoxAdapter(
                    child: Text(widget.fromRecommendations ? l10n.recoSignalNotInList : l10n.ssNotFromLink, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
                  ),
                ),
              if (state.plansFailed && state.items.isNotEmpty)
                SliverPadding(
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.sm, gutter, 0),
                  sliver: SliverToBoxAdapter(
                    child: Semantics(
                      liveRegion: true,
                      child: Text(l10n.ssPlansFailed, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
                    ),
                  ),
                ),
              if (state.items.isEmpty)
                SliverPadding(
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xl, gutter, 0),
                  sliver: SliverToBoxAdapter(
                    child: EmptyState(
                      illustrated: true,
                      icon: Icons.notifications_none_rounded,
                      title: l10n.ssSignalsEmptyTitle,
                      message: l10n.ssSignalsEmptyBody,
                    ),
                  ),
                )
              else ...[
                SliverPadding(
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, 0),
                  sliver: SliverList.builder(
                    itemCount: state.items.length,
                    itemBuilder: (context, i) {
                      final s = state.items[i];
                      final mark = s.id == highlight;
                      return Padding(
                        key: mark ? _highlightKey : ValueKey(s.id),
                        padding: EdgeInsets.only(top: i == 0 ? 0 : AppSpacing.sm),
                        child: FadeRise(
                          index: i,
                          child: LiveSignalCard(
                            signal: s,
                            plan: state.planFor(s.id),
                            highlighted: mark,
                            highlightLabel: widget.fromRecommendations ? l10n.recoFromForYou : null,
                            plansFailed: state.plansFailed,
                          ),
                        ),
                      );
                    },
                  ),
                ),
                SliverPadding(
                  padding: EdgeInsets.symmetric(horizontal: gutter),
                  sliver: SliverToBoxAdapter(child: _LoadMore(state: state)),
                ),
              ],
              SliverPadding(
                padding: EdgeInsets.fromLTRB(gutter, AppSpacing.lg, gutter, AppSpacing.xxl),
                sliver: const SliverToBoxAdapter(child: NotAdviceNotice()),
              ),
            ],
          ),
        );
      },
    );

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.ssMySignals, back: const PageBackButton()),
            Expanded(child: body),
          ],
        ),
      ),
    );
  }
}

/// "عرض المزيد" (طلب واحد بنفس الوقت) + سطر الفشل
class _LoadMore extends ConsumerWidget {
  const _LoadMore({required this.state});

  final StrategySignalsState state;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final failed = state.loadMoreError != null;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (failed) ...[
          const SizedBox(height: AppSpacing.xs),
          Semantics(
            liveRegion: true,
            child: Text(
              strategySignalsFailureFrom(state.loadMoreError!).isOffline ? l10n.ssRefreshOffline : l10n.ssMoreError,
              style: context.textTheme.bodySmall!.copyWith(color: c.fg2),
            ),
          ),
        ],
        if (state.hasMore)
          Padding(
            padding: const EdgeInsets.only(top: AppSpacing.xs),
            child: Align(
              alignment: AlignmentDirectional.centerStart,
              child: AppButton.ghost(
                key: const ValueKey('strategy-signals-more'),
                label: failed ? l10n.tryAgain : l10n.ssShowMore,
                trailingIcon: Icons.expand_more_rounded,
                loading: state.loadingMore,
                compact: true,
                onPressed: () => ref.read(strategySignalsViewModelProvider.notifier).loadMore(),
              ),
            ),
          ),
      ],
    );
  }
}
