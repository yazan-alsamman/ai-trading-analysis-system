import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/format/formatters.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/segment_label.dart';
import '../../../l10n/app_localizations.dart';
import '../../follows/view_models/follows_view_models.dart';
import '../../follows/widgets/follow_button.dart';
import '../data/experts_repository.dart';
import '../models/expert.dart';
import '../view_models/expert_subscriptions_view_model.dart';
import '../widgets/expert_card.dart';
import '../widgets/expert_signals_tab.dart';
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
/// R6c: تبويبين فوق: "Profile" (كل شي فوق) و"Signals" (إشارات الخبير نفسه،
/// [ExpertSignalsTab]). المحادثة: زر "Chat" ببطاقة الاشتراك لما فيها ميزة `chat`
/// والخبير مفعّلها؛ غير هيك ملاحظة "Chat is included in …" (أو ولا شي)؛ اشتراك
/// خلص كان فيه محادثة = "View past chat" (للقراءة بس). سحب للتحديث = الملف + الاشتراكات.
class ExpertDetailScreen extends ConsumerStatefulWidget {
  const ExpertDetailScreen({super.key, required this.expertId});

  final String expertId;

  @override
  ConsumerState<ExpertDetailScreen> createState() => _ExpertDetailScreenState();
}

enum _ExpertTab { profile, signals }

class _ExpertDetailScreenState extends ConsumerState<ExpertDetailScreen> {
  _ExpertTab _tab = _ExpertTab.profile;
  final _plansKey = GlobalKey();

  String get expertId => widget.expertId;

  /// "See plans" من تبويب الإشارات المقفول: رجوع للملف + سكرول لحد الخطط
  void _showPlans() {
    setState(() => _tab = _ExpertTab.profile);
    WidgetsBinding.instance.addPostFrameCallback((_) {
      final target = _plansKey.currentContext;
      if (target == null || !mounted) return;
      Scrollable.ensureVisible(
        target,
        duration: context.reduceMotion ? Duration.zero : AppMotion.medium,
        curve: AppMotion.out,
      );
    });
  }

  Future<void> _refresh(WidgetRef ref) async {
    final subscriptions = ref.read(expertSubscriptionsProvider.notifier).refresh();
    ref
      ..invalidate(expertDetailProvider(expertId))
      ..invalidate(publicProfileProvider(expertId));
    try {
      await ref.read(expertDetailProvider(expertId).future);
    } catch (_) {
      // الخطأ بيبيّن بالشاشة
    }
    await subscriptions;
  }

  @override
  Widget build(BuildContext context) {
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
      body = _tab == _ExpertTab.signals
          ? ExpertSignalsTab(expert: expert, onSeePlans: _showPlans)
          : scroll([
              if (own) ...[
                _OwnProfileNote(text: l10n.expertOwnProfileNote),
                const SizedBox(height: AppSpacing.sm),
              ],
              ExpertProfileCard(expert: expert),
              // Prompt 11: المتابعة المجانية (ثانوية، منفصلة عن الاشتراك تحت)
              const SizedBox(height: AppSpacing.sm),
              _ExpertFollowRow(expertId: expert.id, name: expert.name, own: own),
              ..._subscriptionAndPlans(context, ref, expert, own: own),
            ]);
    }
    final tabs = expert == null
        ? null
        : Padding(
            padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xs),
            child: SegmentedButton<_ExpertTab>(
              showSelectedIcon: false,
              segments: [
                ButtonSegment(value: _ExpertTab.profile, label: SegmentLabel(l10n.expertTabProfile)),
                ButtonSegment(value: _ExpertTab.signals, label: SegmentLabel(l10n.expertTabSignals)),
              ],
              selected: {_tab},
              onSelectionChanged: (selection) {
                AppHaptics.selection();
                setState(() => _tab = selection.first);
              },
            ),
          );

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
              if (tabs != null) tabs,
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
    // R6c: المحادثة = اشتراك فيه `chat` + الخبير مفعّلها
    final canChat = entitled != null && entitled.allowsChat && expert.chatEnabled;
    final chatPlans = expert.chatEnabled ? expert.plansWith('chat') : const [];
    final pastChat = current != null && !current.isEntitled && (current.perks['chat'] ?? false);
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
        SubscriptionStatusCard(
          subscription: entitled,
          expertName: expert.name,
          onChat: canChat ? () => context.pushExpertChat(expert.id) : null,
        ),
      ],
      if (!own && !canChat && pastChat) ...[
        const SizedBox(height: AppSpacing.sm),
        AppButton.secondary(
          label: l10n.chatViewPast,
          icon: Icons.chat_bubble_outline_rounded,
          expand: true,
          onPressed: () => context.pushExpertChat(expert.id),
        ),
      ],
      if (!own && !canChat && chatPlans.isNotEmpty) ...[
        const SizedBox(height: AppSpacing.md),
        _ChatNote(text: l10n.chatIncludedIn(chatPlans.map((p) => p.name).join(', '))),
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
      Semantics(
        key: _plansKey,
        header: true,
        child: Text(l10n.expertPlansTitle, style: context.textTheme.titleMedium),
      ),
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

/// Prompt 11: "المتابعون: N" + زر متابعة ثانوي (compact) + "عرض المنشورات"
/// (الملف العام). المتابعة مجانية ومش اشتراك: الزر الرئيسي بالشاشة بيضل زر
/// الخطة. الملف العام لسّا ما انقرا / فشل → "عرض المنشورات" بس.
class _ExpertFollowRow extends ConsumerWidget {
  const _ExpertFollowRow({required this.expertId, required this.name, required this.own});

  final String expertId;
  final String name;
  final bool own;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final profile = ref.watch(publicProfileProvider(expertId)).valueOrNull;
    final status = profile == null ? null : watchFollowStatus(ref, expertId, profile.followStatus);
    final count = status == null ? null : Formatters.grouped(status.followersCount.toDouble());
    return Wrap(
      spacing: AppSpacing.xs,
      runSpacing: AppSpacing.xs,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        if (count != null)
          Semantics(
            label: l10n.followCountSpoken(l10n.followProfileFollowers, count),
            excludeSemantics: true,
            child: Text.rich(TextSpan(children: [
              TextSpan(text: '${l10n.followProfileFollowers} ', style: context.textTheme.bodySmall),
              TextSpan(text: count, style: context.type.numSmall),
            ])),
          ),
        if (profile != null && profile.followable && !own)
          FollowButton(userId: expertId, name: name, base: profile.followStatus, prominent: false),
        AppButton.ghost(
          label: l10n.followViewPosts,
          compact: true,
          onPressed: () => context.pushUserProfile(expertId),
        ),
      ],
    );
  }
}

/// R6c: "Chat is included in <plans>" (بدل زر Chat لما ما في اشتراك فيه محادثة)
class _ChatNote extends StatelessWidget {
  const _ChatNote({required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(Icons.chat_bubble_outline_rounded, size: AppSizes.iconMd, color: c.fg2),
        const SizedBox(width: AppSpacing.xs),
        Expanded(child: Text(text, style: context.textTheme.bodyMedium!.copyWith(color: c.fg))),
      ],
    );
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
