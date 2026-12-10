import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/format/formatters.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../l10n/app_localizations.dart';
import '../../profile/widgets/profile_identity_card.dart';
import '../data/expert_subscriptions_repository.dart';
import '../data/experts_repository.dart';
import '../models/expert.dart';
import '../models/expert_plan.dart';
import '../subscription_error_text.dart';
import '../view_models/expert_subscriptions_view_model.dart';
import '../view_models/posts_view_model.dart';
import '../views/checkout_screen.dart';
import 'checkout_web_page.dart';

/// السعر مع المدة: "USD 29.00 / month"
String planPriceLabel(AppLocalizations l10n, ExpertPlan plan) {
  final price = Formatters.money(plan.price, plan.currency);
  return plan.interval == PlanInterval.month ? l10n.expertPricePerMonth(price) : l10n.expertPricePerYear(price);
}

/// "Trial: 7 days free, then USD 29.00 / month" (null = ما في تجربة)
String? planTrialLabel(AppLocalizations l10n, ExpertPlan plan) =>
    plan.trialDays > 0 ? l10n.subscribeTrialThen(plan.trialDays, planPriceLabel(l10n, plan)) : null;

/// نتيجة الـ sheet: جلسة دفع انفتحت، أو مشترك أصلًا (409)
sealed class _SheetResult {
  const _SheetResult();
}

final class _Opened extends _SheetResult {
  const _Opened(this.session);
  final CheckoutSession session;
}

final class _AlreadySubscribed extends _SheetResult {
  const _AlreadySubscribed();
}

/// عملية اشتراك وحدة بنفس الوقت لكل navigator جذري (يعني بكل التطبيق)
final _flowRunning = Expando<bool>('subscribeFlow');

/// "Subscribe" (R8): sheet تأكيد قصير → `POST /subscriptions/checkout` → صفحة
/// الدفع بـ WebView → `GET /me/subscriptions` → snackbar حسب الحالة الحقيقية.
/// [plan] = الخطة المختارة (الافتراضي الأرخص). true = صار مشترك.
Future<bool> showSubscribeSheet(BuildContext context, Expert expert, {ExpertPlan? plan}) async {
  final chosen = plan ?? expert.plan;
  final root = Navigator.of(context, rootNavigator: true);
  if (chosen == null || _flowRunning[root] == true || !context.isTopmostRoute) return false;
  _flowRunning[root] = true;
  try {
    return await _subscribeFlow(context, expert, chosen);
  } finally {
    _flowRunning[root] = null;
  }
}

Future<bool> _subscribeFlow(BuildContext context, Expert expert, ExpertPlan plan) async {
  final l10n = AppLocalizations.of(context)!;
  final messenger = ScaffoldMessenger.of(context);
  final container = ProviderScope.containerOf(context, listen: false);
  AppHaptics.light();
  final result = await showModalBottomSheet<_SheetResult>(
    useRootNavigator: true,
    context: context,
    sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    builder: (_) => SubscribeSheet(expert: expert, plan: plan),
  );
  void show(String message, {SnackBarAction? action}) => messenger
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(message), action: action));

  switch (result) {
    case null:
      return false;
    case _AlreadySubscribed():
      // الحالة انقرت من جديد (الـ VM) والبطاقة بتبيّنها
      show(l10n.checkoutAlreadySubscribed(expert.name));
      return false;
    case _Opened(:final session):
      if (!context.mounted) return false;
      final outcome = await openCheckoutScreen(context, session: session, planName: plan.name);
      return _afterCheckout(
        container,
        show,
        l10n,
        expert,
        outcome,
        retry: () {
          if (context.mounted) unawaited(showSubscribeSheet(context, expert, plan: plan));
        },
      );
  }
}

/// الحالة من `GET /me/subscriptions` بس (مش من رابط الصفحة)
Future<bool> _afterCheckout(
  ProviderContainer container,
  void Function(String message, {SnackBarAction? action}) show,
  AppLocalizations l10n,
  Expert expert,
  CheckoutOutcome outcome, {
  required VoidCallback retry,
}) async {
  final vm = container.read(expertSubscriptionsProvider.notifier);
  await vm.refresh();
  container.invalidate(expertDetailProvider(expert.id));
  final entitled = container.read(expertSubscriptionsProvider).valueOrNull?[expert.id]?.isEntitled ?? false;
  if (entitled) {
    AppHaptics.confirm();
    show(l10n.expertSubscribedSnack(expert.name));
    // منشوراته المقفولة: الخادم بيقرّر إذا انفتحت
    if (container.exists(postsViewModelProvider)) {
      unawaited(container.read(postsViewModelProvider.notifier).refresh().catchError((Object _) {}));
    }
    return true;
  }
  switch (outcome) {
    case CheckoutOutcome.failed:
      show(l10n.checkoutFailed, action: SnackBarAction(label: l10n.tryAgain, onPressed: retry));
    case CheckoutOutcome.succeeded || CheckoutOutcome.finished:
      show(l10n.checkoutPending);
    case CheckoutOutcome.expired:
      show(l10n.checkoutExpired);
    case CheckoutOutcome.closed:
      show(l10n.checkoutNothingChanged);
  }
  return false;
}

/// sheet التأكيد: الخطة، السعر، التجربة، "مش نصيحة مالية"، "دفع تجريبي"، وزر
/// "Continue to payment". خطأ → السبب بالـ sheet وما بينفتح شي.
class SubscribeSheet extends ConsumerStatefulWidget {
  const SubscribeSheet({super.key, required this.expert, required this.plan});

  final Expert expert;
  final ExpertPlan plan;

  @override
  ConsumerState<SubscribeSheet> createState() => _SubscribeSheetState();
}

class _SubscribeSheetState extends ConsumerState<SubscribeSheet> {
  bool _busy = false;
  String? _error;

  Future<void> _confirm() async {
    if (_busy) return;
    final l10n = AppLocalizations.of(context)!;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final session = await ref.read(expertSubscriptionsProvider.notifier).checkout(widget.expert.id, widget.plan);
      if (!mounted) return;
      if (session != null) {
        Navigator.of(context).pop(_Opened(session));
        return;
      }
    } on ApiException catch (e) {
      if (!mounted) return;
      if (e.kind == ApiErrorKind.conflict) {
        Navigator.of(context).pop(const _AlreadySubscribed());
        return;
      }
      setState(() => _error = checkoutErrorText(l10n, e, expertName: widget.expert.name));
    } catch (e) {
      if (mounted) setState(() => _error = checkoutErrorText(l10n, e, expertName: widget.expert.name));
    }
    if (mounted) setState(() => _busy = false);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final gutter = AppSpacing.gutter(context);
    final expert = widget.expert;
    final plan = widget.plan;
    final trial = planTrialLabel(l10n, plan);

    Widget note(IconData icon, String label, {Color? background}) {
      final row = Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: AppSizes.iconMd, color: c.fg),
          const SizedBox(width: AppSpacing.xs),
          Expanded(child: Text(label, style: text.bodyMedium!.copyWith(color: c.fg))),
        ],
      );
      return background == null
          ? row
          : DecoratedBox(
              decoration: BoxDecoration(color: background, borderRadius: AppRadii.card),
              child: Padding(padding: const EdgeInsets.all(AppSpacing.sm), child: row),
            );
    }

    return SingleChildScrollView(
      padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.lg),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              ExcludeSemantics(child: ProfileAvatar(name: expert.name, path: null, size: 48)),
              const SizedBox(width: AppSpacing.sm),
              Expanded(
                child: Semantics(
                  header: true,
                  child: Text(l10n.expertSubscribeTo(expert.name), style: text.titleLarge),
                ),
              ),
              IconButton(
                tooltip: MaterialLocalizations.of(context).closeButtonTooltip,
                constraints: const BoxConstraints(minWidth: AppSizes.minTap, minHeight: AppSizes.minTap),
                icon: Icon(Icons.close_rounded, color: c.fg2),
                onPressed: _busy ? null : () => Navigator.of(context).pop(),
              ),
            ],
          ),
          const SizedBox(height: AppSpacing.md),
          // الخطة والسعر والتجربة
          DecoratedBox(
            decoration: BoxDecoration(
              color: c.inset,
              borderRadius: AppRadii.card,
              border: Border.all(color: c.hairline),
            ),
            child: Padding(
              padding: const EdgeInsets.all(AppSpacing.md),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(plan.name, style: text.titleMedium),
                  const SizedBox(height: AppSpacing.xxs),
                  Text(planPriceLabel(l10n, plan), style: context.type.numLarge),
                  if (trial != null) ...[
                    const SizedBox(height: AppSpacing.xs),
                    Text(trial, style: text.bodyMedium!.copyWith(color: c.fg)),
                  ],
                  if (plan.description.isNotEmpty) ...[
                    const SizedBox(height: AppSpacing.sm),
                    Text(plan.description, style: text.bodyMedium),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: AppSpacing.md),
          // نصيحة من شخص، مش نصيحة مالية
          note(Icons.info_outline_rounded, l10n.subscribeNote, background: c.warningSoft),
          const SizedBox(height: AppSpacing.sm),
          // docs/subscriptions.md: "Payments are demo only: no real money"
          note(Icons.credit_card_off_outlined, l10n.subscribeDemoPayments),
          if (_error case final error?) ...[
            const SizedBox(height: AppSpacing.sm),
            Semantics(
              liveRegion: true,
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(Icons.error_outline_rounded, size: AppSizes.iconMd, color: c.danger),
                  const SizedBox(width: AppSpacing.xs),
                  Expanded(child: Text(error, style: text.bodyMedium!.copyWith(color: c.fg))),
                ],
              ),
            ),
          ],
          const SizedBox(height: AppSpacing.lg),
          AppButton(
            label: l10n.subscribeContinue,
            icon: Icons.lock_outline_rounded,
            expand: true,
            loading: _busy,
            onPressed: _confirm,
          ),
          const SizedBox(height: AppSpacing.xs),
          AppButton.ghost(
            label: l10n.cancel,
            expand: true,
            onPressed: _busy ? null : () => Navigator.of(context).pop(),
          ),
        ],
      ),
    );
  }
}
