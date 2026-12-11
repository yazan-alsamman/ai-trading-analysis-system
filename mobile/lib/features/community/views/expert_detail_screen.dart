import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../data/experts_repository.dart';
import '../models/expert.dart';
import '../view_models/expert_subscriptions_view_model.dart';
import '../widgets/expert_card.dart';
import '../widgets/experts_section.dart';
import '../widgets/plan_card.dart';
import '../widgets/subscribe_sheet.dart';
import '../widgets/subscription_status.dart';

/// R8 / R8b: ملف خبير (`GET /experts/{id}`).
/// - فوق: سهم رجوع بس (الاسم ببطاقة الملف، وهو اسم الشاشة للقارئ).
/// - بطاقة الملف، بعدها (مشترك) بطاقة الحالة "Subscribed · <plan>" + التاريخ +
///   Cancel / Resume، بعدها "Plans": بطاقة لكل خطة. مشترك: "Your plan" على
///   خطته وما في أزرار تانية (اشتراك واحد لكل خبير، 409 غير هيك).
/// - زر primary واحد بالشاشة: أول خطة فيها تجربة، وإلا الأرخص.
/// - ملفك إنت: ملاحظة "This is how traders see your profile." بدون أزرار ولا حالة.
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
        if (own) ...[
          _OwnProfileNote(text: l10n.expertOwnProfileNote),
          const SizedBox(height: AppSpacing.sm),
        ],
        ExpertProfileCard(expert: expert),
        ..._subscriptionAndPlans(context, ref, expert, own: own),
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
              // سهم رجوع بس: الاسم ببطاقة الملف (ما في عنوان مكرّر)
              Padding(
                padding: EdgeInsetsDirectional.fromSTEB(gutter - AppSpacing.sm, AppSpacing.xs, gutter, 0),
                child: const Align(alignment: AlignmentDirectional.centerStart, child: PageBackButton()),
              ),
              Expanded(child: body),
            ],
          ),
        ),
      ),
    );
  }

  /// الحالة (مشترك) + "Plans" + بطاقة لكل خطة
  List<Widget> _subscriptionAndPlans(BuildContext context, WidgetRef ref, Expert expert, {required bool own}) {
    final l10n = AppLocalizations.of(context)!;
    final subscription = ref.watch(expertSubscriptionProvider(expert.id));
    final current = own ? null : subscription.valueOrNull;
    final entitled = current != null && current.isEntitled ? current : null;
    final statusFailed = !own && subscription.hasError && !subscription.isLoading && !subscription.hasValue;
    final statusUnknown = !own && !subscription.hasValue;
    final plans = expert.plans;
    final primary = primaryPlanIndex(plans);

    PlanCardAction actionFor(int i) {
      if (own) return PlanCardAction.none;
      if (entitled != null) return plans[i].id == entitled.planId ? PlanCardAction.yourPlan : PlanCardAction.none;
      if (statusFailed) return PlanCardAction.none;
      if (statusUnknown) return PlanCardAction.loading;
      return PlanCardAction.subscribe;
    }

    return [
      if (entitled != null) ...[
        const SizedBox(height: AppSpacing.md),
        SubscriptionStatusCard(subscription: entitled, expertName: expert.name),
      ],
      if (statusFailed) ...[
        const SizedBox(height: AppSpacing.sm),
        // حالة الاشتراك ما انقرت: ما في زر بيكذب، بس Try again
        AppButton.ghost(
          label: l10n.tryAgain,
          icon: Icons.refresh_rounded,
          expand: true,
          onPressed: () => ref.read(expertSubscriptionsProvider.notifier).refresh(),
        ),
      ],
      const SizedBox(height: AppSpacing.lg),
      Semantics(header: true, child: Text(l10n.expertPlansTitle, style: context.textTheme.titleMedium)),
      if (plans.isEmpty)
        Padding(
          padding: const EdgeInsets.only(top: AppSpacing.xs),
          child: Text(l10n.expertNoPlans, style: context.textTheme.bodyMedium),
        ),
      for (final (i, plan) in plans.indexed) ...[
        const SizedBox(height: AppSpacing.sm),
        PlanCard(
          plan: plan,
          action: actionFor(i),
          primary: i == primary,
          subscribeHint: l10n.expertSubscribeToPlan(expert.name, plan.name),
          onSubscribe: () => showSubscribeSheet(context, expert, plan: plan),
        ),
      ],
    ];
  }
}

/// ملاحظة صغيرة فوق ملفك إنت
class _OwnProfileNote extends StatelessWidget {
  const _OwnProfileNote({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return DecoratedBox(
      decoration: BoxDecoration(color: c.infoSoft, borderRadius: AppRadii.card),
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.sm),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(Icons.visibility_outlined, size: AppSizes.iconMd, color: c.fg2),
            const SizedBox(width: AppSpacing.xs),
            Expanded(child: Text(text, style: context.textTheme.bodyMedium!.copyWith(color: c.fg))),
          ],
        ),
      ),
    );
  }
}
