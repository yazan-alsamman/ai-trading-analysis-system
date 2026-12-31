import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/western_digits.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../l10n/app_localizations.dart';
import '../models/expert_subscription.dart';
import '../subscription_error_text.dart';
import '../view_models/expert_subscriptions_view_model.dart';

/// تاريخ قصير مع السنة حسب لغة الواجهة ("Jan 12, 2027" / "١٢ يناير ٢٠٢٧")
String subscriptionDate(BuildContext context, DateTime date) =>
    westernDigits(MaterialLocalizations.of(context).formatShortDate(date.toLocal()));

/// السطر تحت "Subscribed": "Trial until …" / "Renews on …" / "Ends on …"
/// (`past_due`: ما في سطر، الملاحظة تحت بتحكي)
String? subscriptionDateLine(BuildContext context, ExpertSubscription s) {
  final l10n = AppLocalizations.of(context)!;
  if (s.cancelAtPeriodEnd) return l10n.subscriptionEndsOn(subscriptionDate(context, s.currentPeriodEnd));
  return switch (s.status) {
    SubscriptionStatus.trialing => l10n.subscriptionTrialUntil(subscriptionDate(context, s.currentPeriodEnd)),
    SubscriptionStatus.active => l10n.subscriptionRenewsOn(subscriptionDate(context, s.renewsOn)),
    _ => null,
  };
}

/// "Subscribed · <plan>" (أيقونة + كلمة، مش لون بس) + التاريخ، و"Payment problem"
/// لـ `past_due` (3 أيام سماح). عقدة semantics وحدة.
class SubscriptionStatusBlock extends StatelessWidget {
  const SubscriptionStatusBlock({super.key, required this.subscription, required this.expertName});

  final ExpertSubscription subscription;
  final String expertName;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final s = subscription;
    final dateLine = subscriptionDateLine(context, s);
    final pastDue = s.status == SubscriptionStatus.pastDue;
    final grace = s.graceEndsAt;
    final problem = !pastDue
        ? null
        : grace == null
            ? l10n.subscriptionPaymentProblem
            : l10n.subscriptionPaymentProblemUntil(subscriptionDate(context, grace));
    final plan = s.planName.isEmpty ? null : l10n.subscriptionPlan(s.planName);

    return Semantics(
      container: true,
      label: [
        l10n.expertSubscribedLabel(expertName),
        if (plan != null) plan,
        if (dateLine != null) dateLine,
        if (problem != null) problem,
      ].join('. '),
      excludeSemantics: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(Icons.check_circle_rounded, size: AppSizes.iconMd, color: c.accent),
              const SizedBox(width: AppSpacing.xs),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      s.planName.isEmpty ? l10n.expertSubscribed : l10n.subscriptionStatusTitle(s.planName),
                      style: text.titleSmall!.copyWith(color: c.fg),
                    ),
                    if (dateLine != null) ...[
                      const SizedBox(height: AppSpacing.xxs),
                      Text(dateLine, style: text.bodyMedium!.copyWith(color: c.fg2)),
                    ],
                  ],
                ),
              ),
            ],
          ),
          if (problem != null) ...[
            const SizedBox(height: AppSpacing.xs),
            DecoratedBox(
              decoration: BoxDecoration(color: c.warningSoft, borderRadius: AppRadii.card),
              child: Padding(
                padding: const EdgeInsets.all(AppSpacing.sm),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(Icons.warning_amber_rounded, size: AppSizes.iconMd, color: c.fg),
                    const SizedBox(width: AppSpacing.xs),
                    Expanded(child: Text(problem, style: text.bodyMedium!.copyWith(color: c.fg))),
                  ],
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

/// R8b: بطاقة الحالة فوق الخطط بملف الخبير: [SubscriptionStatusBlock] +
/// Cancel / Resume ([SubscriptionActions]). R6c: [onChat] = زر "Chat" (الاشتراك
/// فيه `chat` والخبير مفعّلها)؛ null = ما في زر.
class SubscriptionStatusCard extends StatelessWidget {
  const SubscriptionStatusCard({super.key, required this.subscription, required this.expertName, this.onChat});

  final ExpertSubscription subscription;
  final String expertName;
  final VoidCallback? onChat;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SubscriptionStatusBlock(subscription: subscription, expertName: expertName),
          if (onChat != null) ...[
            const SizedBox(height: AppSpacing.sm),
            Semantics(
              hint: l10n.chatOpenHint(expertName),
              child: AppButton(
                label: l10n.chatOpen,
                icon: Icons.chat_bubble_outline_rounded,
                expand: true,
                onPressed: onChat,
              ),
            ),
          ],
          const SizedBox(height: AppSpacing.sm),
          SubscriptionActions(subscription: subscription, expertName: expertName),
        ],
      ),
    );
  }
}

/// تفاصيل الخبير: "Cancel subscription" (تأكيد بـ dialog، بعدها "Ends on …")
/// أو "Resume" بعد الإلغاء. ما في Undo بالـ snackbar: الـ dialog هو التأكيد.
class SubscriptionActions extends ConsumerStatefulWidget {
  const SubscriptionActions({super.key, required this.subscription, required this.expertName});

  final ExpertSubscription subscription;
  final String expertName;

  @override
  ConsumerState<SubscriptionActions> createState() => _SubscriptionActionsState();
}

class _SubscriptionActionsState extends ConsumerState<SubscriptionActions> {
  bool _busy = false;

  Future<void> _run(Future<ExpertSubscription?> Function(ExpertSubscriptionsViewModel vm) action,
      String Function(ExpertSubscription s) done) async {
    if (_busy) return;
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    void show(String message) => messenger
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
    setState(() => _busy = true);
    try {
      final updated = await action(ref.read(expertSubscriptionsProvider.notifier));
      if (updated != null) show(done(updated));
    } catch (e) {
      show(subscriptionActionErrorText(l10n, e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _cancel() async {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final material = MaterialLocalizations.of(context);
    String date(DateTime d) => westernDigits(material.formatShortDate(d.toLocal()));
    final until = date(widget.subscription.currentPeriodEnd);
    final confirmed = await showDialog<bool>(
      context: context,
      animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
      builder: (dialogContext) => AlertDialog(
        title: Text(l10n.subscriptionCancelTitle(widget.expertName)),
        content: Text(l10n.subscriptionCancelBody(until)),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: Text(l10n.subscriptionKeep),
          ),
          TextButton(
            style: TextButton.styleFrom(foregroundColor: c.danger),
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: Text(l10n.subscriptionCancel),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;
    await _run(
      (vm) => vm.cancel(widget.subscription.expertId),
      (s) => l10n.subscriptionCanceledSnack(date(s.currentPeriodEnd)),
    );
  }

  Future<void> _resume() {
    final l10n = AppLocalizations.of(context)!;
    return _run((vm) => vm.resume(widget.subscription.expertId), (_) => l10n.subscriptionResumedSnack);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final s = widget.subscription;
    final hint = l10n.expertSubscribedLabel(widget.expertName);
    return MergeSemantics(
      child: Semantics(
        hint: hint,
        child: s.cancelAtPeriodEnd
            ? AppButton.secondary(
                label: l10n.subscriptionResume,
                icon: Icons.replay_rounded,
                expand: true,
                loading: _busy,
                onPressed: _resume,
              )
            : AppButton.ghost(
                label: l10n.subscriptionCancel,
                expand: true,
                loading: _busy,
                onPressed: _cancel,
              ),
      ),
    );
  }
}
