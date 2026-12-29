import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/motion.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../signals/view_models/ai_setups_view_model.dart';
import '../models/ai_trade.dart';
import '../view_models/ai_trades_view_models.dart';
import '../widgets/ai_trade_parts.dart';
import '../widgets/ai_trades_failure_text.dart';

/// "AI trades I took": سجل شخصي بالفرص يلي قال المستخدم إنو أخدها (الأحدث أول)،
/// الملخّص من المحمّل بس، صفحات 20 + "Show more". الضغط على سطر = تفاصيل الـ setup.
/// ولا شي هون بيروح لوسيط.
class AiTradesScreen extends ConsumerWidget {
  const AiTradesScreen({super.key});

  Future<void> _refresh(BuildContext context, WidgetRef ref) async {
    final messenger = ScaffoldMessenger.of(context);
    final l10n = AppLocalizations.of(context)!;
    try {
      await ref.read(aiTradesViewModelProvider.notifier).refresh();
    } catch (error) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(
          content: Text(aiTradesIsOffline(error) ? l10n.aiTrRefreshOffline : l10n.aiTrRefreshFailed),
        ));
    }
  }

  void _open(BuildContext context, WidgetRef ref, AiTrade trade) {
    // التفاصيل بتطلع فورًا من السجل، وبعدين الخادم بيكمّل
    final symbol = ref.read(aiSymbolByInstrumentIdProvider)[trade.instrumentId];
    ref.read(aiKnownSetupsProvider.notifier).addAll([trade.toSetup(symbol: symbol)]);
    context.pushAiTradeSetup(trade.setupId);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final trades = ref.watch(aiTradesViewModelProvider);

    final body = trades.when(
      skipLoadingOnRefresh: true,
      loading: () => LoadingRegion(
        child: ListView(
          padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, 0),
          children: [
            for (var i = 0; i < 3; i++) ...[
              if (i > 0) const SizedBox(height: AppSpacing.sm),
              const Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
            ],
          ],
        ),
      ),
      error: (error, _) => Center(
        child: SingleChildScrollView(
          padding: EdgeInsets.symmetric(horizontal: gutter),
          child: AiTradesFailureView(error: error, onRetry: () => ref.invalidate(aiTradesViewModelProvider)),
        ),
      ),
      data: (state) => RefreshIndicator(
        onRefresh: () => _refresh(context, ref),
        color: context.colors.accent,
        child: CustomScrollView(
          physics: const AlwaysScrollableScrollPhysics(),
          slivers: [
            SliverPadding(
              padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, 0),
              sliver: const SliverToBoxAdapter(child: _JournalNote()),
            ),
            if (state.items.isEmpty)
              SliverPadding(
                padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xl, gutter, 0),
                sliver: SliverToBoxAdapter(
                  child: EmptyState(
                    illustrated: true,
                    icon: Icons.menu_book_outlined,
                    title: l10n.aiTrEmptyTitle,
                    message: l10n.aiTrEmptyBody,
                  ),
                ),
              )
            else ...[
              SliverPadding(
                padding: EdgeInsets.fromLTRB(gutter, AppSpacing.lg, gutter, 0),
                sliver: SliverToBoxAdapter(
                  child: AiTradesSummaryView(summary: state.summary, total: state.total, hasMore: state.hasMore),
                ),
              ),
              SliverPadding(
                padding: EdgeInsets.fromLTRB(gutter, AppSpacing.lg, gutter, 0),
                sliver: SliverList.builder(
                  itemCount: state.items.length,
                  itemBuilder: (context, i) {
                    final trade = state.items[i];
                    return Padding(
                      key: ValueKey(trade.setupId),
                      padding: EdgeInsets.only(top: i == 0 ? 0 : AppSpacing.sm),
                      child: FadeRise(
                        index: i,
                        child: AiTradeRow(trade: trade, onTap: () => _open(context, ref, trade)),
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
      ),
    );

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.aiTrTitle, back: const PageBackButton()),
            Expanded(child: body),
          ],
        ),
      ),
    );
  }
}

/// "سجل شخصي، ولا شي بيروح لوسيط" (فوق القائمة دايمًا)
class _JournalNote extends StatelessWidget {
  const _JournalNote();

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    return AppCard(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(child: Icon(Icons.menu_book_outlined, size: AppSizes.iconMd, color: c.accent)),
          const SizedBox(width: AppSpacing.sm),
          Expanded(child: Text(l10n.aiTrIntro, style: context.textTheme.bodyMedium)),
        ],
      ),
    );
  }
}

/// "Show more" (طلب واحد بنفس الوقت) + سطر الفشل
class _LoadMore extends ConsumerWidget {
  const _LoadMore({required this.state});

  final AiTradesState state;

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
            child: Text(l10n.aiTrMoreError, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
          ),
        ],
        if (state.hasMore)
          Padding(
            padding: const EdgeInsets.only(top: AppSpacing.xs),
            child: Align(
              alignment: AlignmentDirectional.centerStart,
              child: AppButton.ghost(
                key: const ValueKey('ai-trades-more'),
                label: failed ? l10n.tryAgain : l10n.aiPastMore,
                trailingIcon: Icons.expand_more_rounded,
                loading: state.loadingMore,
                compact: true,
                onPressed: () => ref.read(aiTradesViewModelProvider.notifier).loadMore(),
              ),
            ),
          ),
      ],
    );
  }
}
