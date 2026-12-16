import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/app_lifecycle.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/motion.dart';
import '../../../l10n/app_localizations.dart';
import '../models/expert.dart';
import '../view_models/expert_subscriptions_view_model.dart';
import '../view_models/experts_view_model.dart';
import 'expert_card.dart';

/// R8: التطبيق رجع من الخلفية وهالشاشة هي الظاهرة (route فوق، تبويب ظاهر،
/// [enabled]) → `GET /me/subscriptions` من جديد (+ [onResume]). ولا polling.
class RefreshSubscriptionsOnResume extends ConsumerStatefulWidget {
  const RefreshSubscriptionsOnResume({super.key, required this.child, this.enabled = true, this.onResume});

  final Widget child;
  final bool enabled;
  final VoidCallback? onResume;

  @override
  ConsumerState<RefreshSubscriptionsOnResume> createState() => _RefreshSubscriptionsOnResumeState();
}

class _RefreshSubscriptionsOnResumeState extends ConsumerState<RefreshSubscriptionsOnResume> {
  @override
  Widget build(BuildContext context) {
    ref.listen<bool>(appActiveProvider, (previous, active) {
      if (previous != false || !active || !widget.enabled || !mounted) return;
      if (!TickerMode.valuesOf(context).enabled || !(ModalRoute.of(context)?.isCurrent ?? true)) return;
      ref.read(expertSubscriptionsProvider.notifier).refresh();
      widget.onResume?.call();
    });
    return widget.child;
  }
}

/// شو بيحتاج القسم من القائمة (record = مساواة بالقيمة)
typedef _SectionView = ({
  bool hasData,
  Object? error,
  List<Expert> items,
  bool hasMore,
  bool loadingMore,
  bool loadMoreFailed,
});

_SectionView _viewOf(AsyncValue<ExpertsFeed> value) {
  final feed = value.hasError ? null : value.valueOrNull;
  return (
    hasData: feed != null,
    error: value.hasError ? value.error : null,
    items: feed?.items ?? const [],
    hasMore: feed?.hasMore ?? false,
    loadingMore: feed?.loadingMore ?? false,
    loadMoreFailed: feed?.loadMoreFailed ?? false,
  );
}

/// قسم Experts بتبويب Community (R8، الخادم دايمًا): قائمة كسولة بصفحات
/// تلقائية قرب الآخر (طلب واحد بالمرة)، سحب للتحديث (الخبراء + الاشتراكات)،
/// وتحميل / فاضي / خطأ / بدون اتصال. [active] = القسم الظاهر (للرجوع من الخلفية).
class ExpertsSection extends ConsumerWidget {
  const ExpertsSection({super.key, this.active = true});

  final bool active;

  static const int loadMoreThreshold = 3;

  Future<void> _refresh(BuildContext context, WidgetRef ref) async {
    final subscriptions = ref.read(expertSubscriptionsProvider.notifier).refresh();
    try {
      await ref.read(expertsViewModelProvider.notifier).refresh();
    } catch (error) {
      if (!context.mounted) return;
      final l10n = AppLocalizations.of(context)!;
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(
          content: Text(error is ExpertsListOfflineException ? l10n.expertOffline : l10n.expertsLoadError),
        ));
    }
    await subscriptions;
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final view = ref.watch(expertsViewModelProvider.select(_viewOf));
    final padding = EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl);

    Widget refreshable(Widget child) => RefreshSubscriptionsOnResume(
          enabled: active,
          child: RefreshIndicator(
            color: context.colors.accent,
            onRefresh: () => _refresh(context, ref),
            child: child,
          ),
        );

    Widget scroll(List<Widget> children) => refreshable(ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: padding,
          children: children,
        ));

    final intro = Text(l10n.expertsIntro, style: context.textTheme.bodyMedium);

    if (view.error case final error?) {
      return scroll([
        if (error is ExpertsListOfflineException)
          EmptyState(
            illustrated: true,
            icon: Icons.cloud_off_outlined,
            title: l10n.offlineBannerTitle,
            message: l10n.expertsOfflineBody,
            actionLabel: l10n.tryAgain,
            onAction: () => ref.invalidate(expertsViewModelProvider),
          )
        else
          ErrorState(message: l10n.expertsLoadError, onRetry: () => ref.invalidate(expertsViewModelProvider)),
      ]);
    }
    if (!view.hasData) {
      return scroll([
        intro,
        const SizedBox(height: AppSpacing.md),
        LoadingRegion(
          child: Column(children: [
            for (var i = 0; i < 2; i++) ...[
              if (i > 0) const SizedBox(height: AppSpacing.md),
              const Skeleton(height: AppSpacing.huge * 4, radius: AppRadii.card),
            ],
          ]),
        ),
      ]);
    }
    final items = view.items;
    if (items.isEmpty) {
      return scroll([intro, EmptyState(icon: Icons.support_agent_rounded, title: l10n.expertsEmpty)]);
    }

    final vm = ref.read(expertsViewModelProvider.notifier);
    final footer = view.hasMore || view.loadingMore || view.loadMoreFailed;
    final canAutoLoad = view.hasMore && !view.loadingMore && !view.loadMoreFailed;
    var requested = false;

    return refreshable(ListView.builder(
      physics: const AlwaysScrollableScrollPhysics(),
      padding: padding,
      itemCount: 1 + items.length + (footer ? 1 : 0),
      findChildIndexCallback: (key) {
        if (key is! ValueKey<String>) return null;
        final index = items.indexWhere((e) => e.id == key.value);
        return index < 0 ? null : index + 1;
      },
      itemBuilder: (context, index) {
        if (index == 0) return intro;
        final i = index - 1;
        if (i < items.length) {
          if (canAutoLoad && !requested && i >= items.length - loadMoreThreshold) {
            requested = true;
            WidgetsBinding.instance.addPostFrameCallback((_) => vm.loadMore());
          }
          final card = ExpertCard(expert: items[i]);
          return Padding(
            key: ValueKey<String>(items[i].id),
            padding: const EdgeInsets.only(top: AppSpacing.md),
            child: i < 6 ? FadeRise(index: i, child: card) : card,
          );
        }
        return Padding(
          padding: const EdgeInsets.only(top: AppSpacing.md),
          child: view.loadMoreFailed
              ? Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Semantics(
                      liveRegion: true,
                      child: Text(l10n.expertsLoadMoreError,
                          style: context.textTheme.bodyMedium, textAlign: TextAlign.center),
                    ),
                    AppButton.ghost(label: l10n.tryAgain, icon: Icons.refresh_rounded, expand: true, onPressed: vm.loadMore),
                  ],
                )
              : const Center(
                  child: Padding(
                    padding: EdgeInsets.all(AppSpacing.sm),
                    child: LoadingRegion(child: SizedBox.square(dimension: 24, child: CircularProgressIndicator(strokeWidth: 2))),
                  ),
                ),
        );
      },
    ));
  }
}
