import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../profile/widgets/profile_identity_card.dart';
import '../models/expert_plan.dart';
import '../models/expert_subscriber.dart';
import '../models/expert_subscription.dart';
import '../view_models/expert_subscribers_view_model.dart';
import '../widgets/plan_card.dart';
import '../widgets/subscription_status.dart';

// ═══════════════════════════════════════════════════════════
// R6e: مشتركين الخبير (من مربع "Subscribers" بلوحة الخبير)
// ═══════════════════════════════════════════════════════════
//
// فلاتر: Active (الافتراضي) · Trialing · Past due · Canceled · Expired · All
// (All = ما في `status`). قائمة lazy (50 بالصفحة، الجاية قرب الآخر)، سحب =
// من الأول، skeletons، فاضي لكل فلتر، خطأ + Try again، offline. البطاقة مش
// قابلة للضغط (ما في صفحة ملف للمشترك لسّا) وعقدة semantics وحدة. ما في إيميل.

/// سطر التاريخ الوحيد بالبطاقة (ما في حقل "ends on" بالعقد):
/// - active بلا إلغاء → "Renews <current_period_end>"
/// - active ملغى بآخر الفترة → "Ends <current_period_end>"
/// - trialing → "Trial ends <current_period_end>" (docs/subscriptions.md: أول دفعة
///   عند `current_period_end`؛ C1 تأكّد بالكود: backend payments/service.py بيحط
///   `current_period_end = now + trial_days` للتجربة)
/// - trialing ملغى (cancel_at_period_end) → نفس السطر + "· Won't renew"
///   ([subscriberWontRenew]، بالبطاقة أيقونة + كلمة بلون تحذير هادي)
/// - past_due → "Payment overdue since <past_due_since>"
/// - canceled / expired → "Ended <ended_at>"
/// تاريخ ناقص = ما في سطر (أبدًا "null" ولا عنوان فاضي).
String? subscriberDateLine(AppLocalizations l10n, ExpertSubscriber s, String Function(DateTime date) format) {
  String? line(DateTime? date, String Function(String) text) => date == null ? null : text(format(date));
  return switch (s.status) {
    SubscriptionStatus.active when s.cancelAtPeriodEnd => line(s.currentPeriodEnd, l10n.subsEnds),
    SubscriptionStatus.active => line(s.currentPeriodEnd, l10n.subsRenews),
    SubscriptionStatus.trialing => line(s.currentPeriodEnd, l10n.subsTrialEnds),
    SubscriptionStatus.pastDue => line(s.pastDueSince, l10n.subsOverdueSince),
    SubscriptionStatus.canceled || SubscriptionStatus.expired => line(s.endedAt, l10n.subsEnded),
  };
}

/// تجربة ملغاة: بتضل "Trialing" (الخادم ما بيغيّر الحالة) بس ما رح تتجدّد
bool subscriberWontRenew(ExpertSubscriber s) => s.status == SubscriptionStatus.trialing && s.cancelAtPeriodEnd;

/// كلمة الحالة (مع أيقونة بالبطاقة، أبدًا لون بس)
String subscriberStatusLabel(AppLocalizations l10n, SubscriptionStatus status) => switch (status) {
      SubscriptionStatus.active => l10n.subsStatusActive,
      SubscriptionStatus.trialing => l10n.subsStatusTrialing,
      SubscriptionStatus.pastDue => l10n.subsStatusPastDue,
      SubscriptionStatus.canceled => l10n.subsStatusCanceled,
      SubscriptionStatus.expired => l10n.subsStatusExpired,
    };

IconData _statusIcon(SubscriptionStatus status) => switch (status) {
      SubscriptionStatus.active => Icons.check_circle_outline_rounded,
      SubscriptionStatus.trialing => Icons.hourglass_top_rounded,
      SubscriptionStatus.pastDue => Icons.error_outline_rounded,
      SubscriptionStatus.canceled => Icons.cancel_outlined,
      SubscriptionStatus.expired => Icons.event_busy_outlined,
    };

String _filterLabel(AppLocalizations l10n, SubscribersFilter filter) => switch (filter) {
      SubscribersFilter.active => l10n.subsStatusActive,
      SubscribersFilter.trialing => l10n.subsStatusTrialing,
      SubscribersFilter.pastDue => l10n.subsStatusPastDue,
      SubscribersFilter.canceled => l10n.subsStatusCanceled,
      SubscribersFilter.expired => l10n.subsStatusExpired,
      SubscribersFilter.all => l10n.subsFilterAll,
    };

String _emptyTitle(AppLocalizations l10n, SubscribersFilter filter) => switch (filter) {
      SubscribersFilter.active => l10n.subsEmptyActive,
      SubscribersFilter.trialing => l10n.subsEmptyTrialing,
      SubscribersFilter.pastDue => l10n.subsEmptyPastDue,
      SubscribersFilter.canceled => l10n.subsEmptyCanceled,
      SubscribersFilter.expired => l10n.subsEmptyExpired,
      SubscribersFilter.all => l10n.subsEmptyAll,
    };

bool _offline(Object? error) => error is ApiException && error.isOffline;

class ExpertSubscribersScreen extends ConsumerWidget {
  const ExpertSubscribersScreen({super.key});

  /// قبل آخر القائمة بهالعدد: الصفحة الجاية
  static const _prefetch = 5;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final filter = ref.watch(subscribersFilterProvider);
    final list = ref.watch(expertSubscribersViewModelProvider(filter));
    final vm = ref.read(expertSubscribersViewModelProvider(filter).notifier);
    final data = list.valueOrNull;

    Widget scrollable(List<Widget> children) => ListView(
          physics: const AlwaysScrollableScrollPhysics(),
          padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
          children: children,
        );

    final Widget body;
    if (data == null && list.hasError) {
      final offline = _offline(list.error);
      body = scrollable([
        offline
            ? EmptyState(
                icon: Icons.cloud_off_rounded,
                title: l10n.subsOfflineTitle,
                message: l10n.dashOfflineSection,
                actionLabel: l10n.tryAgain,
                onAction: () => ref.invalidate(expertSubscribersViewModelProvider(filter)),
              )
            : ErrorState(
                message: l10n.subsLoadError,
                onRetry: () => ref.invalidate(expertSubscribersViewModelProvider(filter)),
              ),
      ]);
    } else if (data == null) {
      body = scrollable([
        LoadingRegion(
          child: Semantics(
            label: l10n.subsLoading,
            child: Column(
              children: [
                for (var i = 0; i < 4; i++) ...[
                  if (i > 0) const SizedBox(height: AppSpacing.sm),
                  const Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
                ],
              ],
            ),
          ),
        ),
      ]);
    } else if (data.forbidden) {
      body = scrollable([
        EmptyState(
          illustrated: true,
          icon: Icons.lock_outline_rounded,
          title: l10n.subsForbiddenTitle,
          message: l10n.subsForbiddenBody,
        ),
      ]);
    } else if (data.items.isEmpty) {
      body = scrollable([
        EmptyState(
          illustrated: filter == SubscribersFilter.all,
          icon: Icons.group_outlined,
          title: _emptyTitle(l10n, filter),
          message: filter == SubscribersFilter.all ? l10n.subsEmptyAllBody : l10n.subsEmptyFilterBody,
        ),
      ]);
    } else {
      final items = data.items;
      final footer = data.hasMore || data.loadingMore || data.moreFailed;
      body = ListView.builder(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
        itemCount: items.length + (footer ? 1 : 0),
        itemBuilder: (context, i) {
          if (i >= items.length) {
            return _MoreFooter(failed: data.moreFailed, onRetry: vm.retryMore);
          }
          if (i >= items.length - _prefetch && data.hasMore && !data.loadingMore && !data.moreFailed) {
            WidgetsBinding.instance.addPostFrameCallback((_) => vm.loadMore());
          }
          return Padding(
            padding: EdgeInsets.only(top: i == 0 ? 0 : AppSpacing.sm),
            child: SubscriberCard(subscriber: items[i]),
          );
        },
      );
    }

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.dashSubscribers, back: const PageBackButton()),
            if (!(data?.forbidden ?? false))
              _FilterChips(
                selected: filter,
                onSelected: (next) => ref.read(subscribersFilterProvider.notifier).state = next,
              ),
            Expanded(
              child: RefreshIndicator(
                color: context.colors.accent,
                onRefresh: () async {
                  try {
                    await vm.refresh();
                  } catch (error) {
                    // القائمة القديمة بتضل؛ سطر واحد بالسبب
                    if (!context.mounted || list.valueOrNull == null) return;
                    ScaffoldMessenger.of(context)
                      ..hideCurrentSnackBar()
                      ..showSnackBar(SnackBar(
                        content: Text(_offline(error) ? l10n.dashOfflineSection : l10n.subsLoadError),
                      ));
                  }
                },
                child: body,
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// الفلاتر بصف بيتمرّر أفقيًا (بالخط الكبير كمان، ما في قصّ)
class _FilterChips extends StatelessWidget {
  const _FilterChips({required this.selected, required this.onSelected});

  final SubscribersFilter selected;
  final ValueChanged<SubscribersFilter> onSelected;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.sm),
      child: Row(
        children: [
          for (final (i, f) in SubscribersFilter.values.indexed) ...[
            if (i > 0) const SizedBox(width: AppSpacing.xs),
            ChoiceChip(
              label: Text(_filterLabel(l10n, f)),
              selected: f == selected,
              onSelected: (_) {
                if (f == selected) return;
                AppHaptics.selection();
                onSelected(f);
              },
            ),
          ],
        ],
      ),
    );
  }
}

class _MoreFooter extends StatelessWidget {
  const _MoreFooter({required this.failed, required this.onRetry});

  final bool failed;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    if (!failed) {
      return Padding(
        padding: const EdgeInsets.only(top: AppSpacing.sm),
        child: LoadingRegion(
          child: Semantics(
            label: l10n.subsLoading,
            child: const Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
          ),
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.md),
      child: Column(
        children: [
          Text(l10n.subsMoreFailed, style: context.textTheme.bodyMedium, textAlign: TextAlign.center),
          AppButton.ghost(label: l10n.tryAgain, icon: Icons.refresh_rounded, compact: true, onPressed: onRetry),
        ],
      ),
    );
  }
}

/// بطاقة مشترك: صورة بالحرف الأول، الاسم، الخطة، الحالة (أيقونة + كلمة)، السعر،
/// سطر تاريخ واحد، "Subscribed since". مش قابلة للضغط (ولا شكلها قابل).
/// عقدة semantics وحدة.
class SubscriberCard extends StatelessWidget {
  const SubscriberCard({super.key, required this.subscriber});

  final ExpertSubscriber subscriber;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final s = subscriber;
    String date(DateTime d) => subscriptionDate(context, d);
    final name = s.name.isEmpty ? l10n.chatSubscriberFallback : s.name;
    final plan = s.planName.isEmpty ? null : s.planName;
    final status = subscriberStatusLabel(l10n, s.status);
    final dateLine = subscriberDateLine(l10n, s, date);
    final wontRenew = subscriberWontRenew(s);
    final since = l10n.subsSince(date(s.createdAt));
    final price = switch ((s.price, s.currency)) {
      (final p?, final cur?) => [
          amountLabel(context, p, cur),
          if (s.interval case final i?) i == PlanInterval.month ? l10n.planPerMonth : l10n.planPerYear,
        ].join(' '),
      _ => null,
    };
    final spoken = [
      name,
      if (plan != null) l10n.subsPlanSpoken(plan),
      status,
      if (price != null) price,
      if (dateLine != null) dateLine,
      if (wontRenew) l10n.subsWontRenew,
      since,
    ].join('. ');

    return Semantics(
      container: true,
      label: spoken,
      excludeSemantics: true,
      child: AppCard(
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ProfileAvatar(name: name, path: null, size: 40),
            const SizedBox(width: AppSpacing.sm),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(name, style: text.titleSmall!.copyWith(color: c.fg)),
                  if (plan != null) ...[
                    const SizedBox(height: AppSpacing.xxs),
                    Text(plan, style: text.bodyMedium),
                  ],
                  const SizedBox(height: AppSpacing.xs),
                  Wrap(
                    spacing: AppSpacing.sm,
                    runSpacing: AppSpacing.xxs,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      _StatusChip(icon: _statusIcon(s.status), label: status),
                      if (price != null) Text(price, style: text.bodyMedium!.copyWith(color: c.fg)),
                    ],
                  ),
                  if (dateLine != null || wontRenew) ...[
                    const SizedBox(height: AppSpacing.xs),
                    Wrap(
                      spacing: AppSpacing.xs,
                      runSpacing: AppSpacing.xxs,
                      crossAxisAlignment: WrapCrossAlignment.center,
                      children: [
                        if (dateLine != null) Text(dateLine, style: text.bodyMedium!.copyWith(color: c.fg2)),
                        if (dateLine != null && wontRenew) Text('·', style: text.bodyMedium!.copyWith(color: c.fg2)),
                        if (wontRenew) const _WontRenew(),
                      ],
                    ),
                  ],
                  const SizedBox(height: AppSpacing.xxs),
                  Text(since, style: text.bodySmall),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// "Won't renew": أيقونة + كلمة بلون تحذير هادي (أبدًا لون بس)
class _WontRenew extends StatelessWidget {
  const _WontRenew();

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(Icons.event_busy_rounded, size: AppSizes.iconSm, color: c.warning),
        const SizedBox(width: AppSpacing.xxs),
        Flexible(
          child: Text(
            AppLocalizations.of(context)!.subsWontRenew,
            style: context.textTheme.bodyMedium!.copyWith(color: c.fg, fontWeight: FontWeight.w600),
          ),
        ),
      ],
    );
  }
}

/// الحالة: أيقونة + كلمة على خلفية هادية (لون محايد: الكلمة هي المعنى)
class _StatusChip extends StatelessWidget {
  const _StatusChip({required this.icon, required this.label});

  final IconData icon;
  final String label;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return DecoratedBox(
      decoration: BoxDecoration(
        color: c.inset,
        borderRadius: BorderRadius.circular(AppSpacing.md),
        border: Border.all(color: c.hairline),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(icon, size: AppSizes.iconSm, color: c.fg2),
            const SizedBox(width: AppSpacing.xxs),
            Flexible(child: Text(label, style: context.textTheme.labelMedium!.copyWith(color: c.fg))),
          ],
        ),
      ),
    );
  }
}
