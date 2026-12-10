import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../data/experts_repository.dart';
import '../view_models/expert_subscriptions_view_model.dart';
import '../widgets/expert_card.dart';
import '../widgets/experts_section.dart';

/// R8: ملف خبير (`GET /experts/{id}`): الملف، وتحت الاشتراك:
/// - مش مشترك: كل الخطط الفعّالة (السعر، المدة، التجربة) + "Subscribe" لكل وحدة.
/// - مشترك: "Subscribed" + التاريخ + "Cancel subscription" / "Resume".
/// - ملفك إنت: بدون Subscribe (الخادم بيرجع 400).
/// المحادثة مش هون لحد R6c. سحب للتحديث = الملف + الاشتراكات.
class ExpertDetailScreen extends ConsumerWidget {
  const ExpertDetailScreen({super.key, required this.expertId});

  final String expertId;

  Future<void> _refresh(WidgetRef ref) async {
    final subscriptions = ref.read(expertSubscriptionsProvider.notifier).refresh();
    ref.invalidate(expertDetailProvider(expertId));
    try {
      await ref.read(expertDetailProvider(expertId).future);
    } catch (_) {
      // الخطأ بيبيّن بالشاشة
    }
    await subscriptions;
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final detail = ref.watch(expertDetailProvider(expertId));
    final expert = detail.valueOrNull;
    final own = ref.watch(isOwnExpertProvider(expertId));
    final subscribed = ref.watch(expertSubscriptionProvider(expertId)).valueOrNull?.isEntitled ?? false;

    Widget scroll(List<Widget> children) => RefreshIndicator(
          color: context.colors.accent,
          onRefresh: () => _refresh(ref),
          child: ListView(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
            children: children,
          ),
        );

    final Widget body;
    if (detail.hasError && expert == null) {
      final error = detail.error;
      final offline = error is ApiException && error.isOffline;
      body = scroll([
        if (offline)
          EmptyState(
            illustrated: true,
            icon: Icons.cloud_off_outlined,
            title: l10n.offlineBannerTitle,
            message: l10n.expertsOfflineBody,
            actionLabel: l10n.tryAgain,
            onAction: () => ref.invalidate(expertDetailProvider(expertId)),
          )
        else
          ErrorState(message: l10n.expertLoadError, onRetry: () => ref.invalidate(expertDetailProvider(expertId))),
      ]);
    } else if (expert == null && detail.isLoading) {
      body = scroll([
        const LoadingRegion(
          child: Column(children: [
            Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card),
            SizedBox(height: AppSpacing.md),
            Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
          ]),
        ),
      ]);
    } else if (expert == null) {
      body = scroll([EmptyState(icon: Icons.person_off_outlined, title: l10n.expertNotFound)]);
    } else {
      body = scroll([
        ExpertProfileSummary(expert: expert, large: true),
        if (!own) ...[
          const SizedBox(height: AppSpacing.lg),
          Semantics(
            header: true,
            child: Text(
              subscribed ? l10n.expertSubscriptionTitle : l10n.expertPlansTitle,
              style: context.textTheme.titleMedium,
            ),
          ),
          if (expert.plans.isEmpty && !subscribed)
            Padding(
              padding: const EdgeInsets.only(top: AppSpacing.xs),
              child: Text(l10n.expertNoPlans, style: context.textTheme.bodyMedium),
            ),
          ExpertSubscriptionArea(expert: expert, manage: true),
        ],
      ]);
    }

    return RefreshSubscriptionsOnResume(
      onResume: () => ref.invalidate(expertDetailProvider(expertId)),
      child: Scaffold(
        body: SafeArea(
          bottom: false,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              PageHeader(title: expert?.name ?? l10n.toolExperts, back: const PageBackButton()),
              Expanded(child: body),
            ],
          ),
        ),
      ),
    );
  }
}
