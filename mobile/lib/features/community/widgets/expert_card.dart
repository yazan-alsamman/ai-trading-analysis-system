import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../../../models/user_model.dart';
import '../../profile/widgets/profile_identity_card.dart';
import '../models/expert.dart';
import '../view_models/expert_subscriptions_view_model.dart';
import 'subscribe_sheet.dart';
import 'subscription_status.dart';

/// اسم فئة السوق (EN + AR)
String expertMarketName(AppLocalizations l10n, ExpertMarket market) => switch (market) {
      ExpertMarket.forex => l10n.expertMarketForex,
      ExpertMarket.gold => l10n.expertMarketGold,
      ExpertMarket.commodities => l10n.expertMarketCommodities,
      ExpertMarket.crypto => l10n.expertMarketCrypto,
      ExpertMarket.stocks => l10n.expertMarketStocks,
      ExpertMarket.indices => l10n.expertMarketIndices,
    };

/// اسم اللغة (EN + AR)
String expertLanguageName(AppLocalizations l10n, ExpertLanguage language) => switch (language) {
      ExpertLanguage.ar => l10n.langNameArabic,
      ExpertLanguage.en => l10n.langNameEnglish,
      ExpertLanguage.fr => l10n.langNameFrench,
      ExpertLanguage.de => l10n.langNameGerman,
      ExpertLanguage.es => l10n.langNameSpanish,
      ExpertLanguage.tr => l10n.langNameTurkish,
    };

/// الخبير = الحساب الداخل (ملفه هو: ما في Subscribe، الخادم بيرجع 400)
final isOwnExpertProvider = Provider.autoDispose.family<bool, String>(
  (ref, expertId) => ref.watch(cacheOwnerProvider) == expertId,
);

/// الاسم + شارة Expert، النبذة، الأسواق، اللغات، وقت الرد (الحقول يلي الخادم
/// بيرجعها بس). مشتركة بين البطاقة والتفاصيل.
class ExpertProfileSummary extends StatelessWidget {
  const ExpertProfileSummary({super.key, required this.expert, this.large = false});

  final Expert expert;
  final bool large;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;

    Widget line(IconData icon, String value) => Padding(
          padding: const EdgeInsets.only(top: AppSpacing.xs),
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(icon, size: AppSizes.iconSm, color: c.fg3),
              const SizedBox(width: AppSpacing.xs),
              Expanded(child: Text(value, style: text.bodySmall!.copyWith(color: c.fg2))),
            ],
          ),
        );

    final markets = [for (final m in expert.markets) expertMarketName(l10n, m)];
    final languages = [for (final l in expert.languages) expertLanguageName(l10n, l)];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            ExcludeSemantics(child: ProfileAvatar(name: expert.name, path: null, size: large ? 64 : 48)),
            const SizedBox(width: AppSpacing.sm),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Semantics(
                    header: true,
                    child: Text(expert.name, style: large ? text.titleLarge : text.titleMedium),
                  ),
                  const SizedBox(height: AppSpacing.xxs),
                  const RoleBadge(role: UserRole.expert),
                ],
              ),
            ),
          ],
        ),
        if (expert.headline.isNotEmpty) ...[
          const SizedBox(height: AppSpacing.sm),
          Text(expert.headline, style: text.bodyMedium!.copyWith(color: c.fg)),
        ],
        if (markets.isNotEmpty) ...[
          const SizedBox(height: AppSpacing.sm),
          Semantics(
            label: l10n.expertMarkets(markets.join(', ')),
            excludeSemantics: true,
            child: Wrap(
              spacing: AppSpacing.xs,
              runSpacing: AppSpacing.xs,
              children: [
                for (final m in markets)
                  DecoratedBox(
                    decoration: BoxDecoration(color: c.selected, borderRadius: AppRadii.badge),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs / 2),
                      child: Text(m, style: text.labelMedium!.copyWith(color: c.fg2)),
                    ),
                  ),
              ],
            ),
          ),
        ],
        if (languages.isNotEmpty)
          Semantics(
            label: l10n.expertLanguages(languages.join(', ')),
            excludeSemantics: true,
            child: line(Icons.translate_rounded, languages.join(', ')),
          ),
        if (expert.responseTimeHint case final hint?)
          Semantics(
            label: l10n.expertResponseTime(hint),
            excludeSemantics: true,
            child: line(Icons.schedule_rounded, hint),
          ),
      ],
    );
  }
}

/// بطاقة خبير بالقائمة: الملف + تحت حالة الاشتراك (من `GET /me/subscriptions`):
/// - مش مشترك: الخطة الأرخص (السعر، التجربة) + "Subscribe".
/// - مشترك: "Subscribed" + الخطة + "Trial until / Renews on / Ends on".
/// - ملفك إنت: ولا شي.
/// كبسة على البطاقة = التفاصيل (كل الخطط، إلغاء / رجوع).
class ExpertCard extends ConsumerWidget {
  const ExpertCard({super.key, required this.expert});

  final Expert expert;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final own = ref.watch(isOwnExpertProvider(expert.id));
    return AppCard(
      onTap: () => context.pushExpertDetail(expert.id),
      semanticLabel: l10n.expertOpenProfile(expert.name),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          ExpertProfileSummary(expert: expert),
          if (!own) ExpertSubscriptionArea(expert: expert),
        ],
      ),
    );
  }
}

/// حالة الاشتراك تحت الملف (البطاقة، والتفاصيل مع [manage]): تحميل / خطأ /
/// مشترك / مش مشترك. الحالة ما انقرت بعد: مكان الزر محجوز، بدون زر بيكذب.
/// مش مشترك وما في خطة = ولا شي. بمسافة فوق لحالها.
class ExpertSubscriptionArea extends ConsumerWidget {
  const ExpertSubscriptionArea({super.key, required this.expert, this.manage = false});

  final Expert expert;

  /// التفاصيل: إلغاء / رجوع تحت الحالة، وخطة لكل زر Subscribe
  final bool manage;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final area = _area(context, ref);
    return area == null ? const SizedBox.shrink() : Padding(padding: const EdgeInsets.only(top: AppSpacing.md), child: area);
  }

  Widget? _area(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;
    final subscription = ref.watch(expertSubscriptionProvider(expert.id));
    final plans = manage ? expert.plans : [if (expert.plan case final plan?) plan];

    final current = subscription.valueOrNull;
    if (subscription.hasError && !subscription.isLoading && !subscription.hasValue) {
      return AppButton.ghost(
        label: l10n.tryAgain,
        icon: Icons.refresh_rounded,
        expand: true,
        compact: true,
        onPressed: () => ref.read(expertSubscriptionsProvider.notifier).refresh(),
      );
    }
    if (!subscription.hasValue) {
      return const Skeleton(height: AppSizes.buttonHeightSm, radius: AppRadii.pillAll);
    }

    if (current != null && current.isEntitled) {
      return Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SubscriptionStatusBlock(subscription: current, expertName: expert.name),
          if (manage) ...[
            const SizedBox(height: AppSpacing.sm),
            SubscriptionActions(subscription: current, expertName: expert.name),
          ],
        ],
      );
    }

    if (plans.isEmpty) return null;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final (i, plan) in plans.indexed) ...[
          if (i > 0) const SizedBox(height: AppSpacing.md),
          Text(l10n.expertPlanLine(plan.name, planPriceLabel(l10n, plan)), style: text.bodySmall!.copyWith(color: c.fg2)),
          if (planTrialLabel(l10n, plan) case final trial?)
            Text(trial, style: text.bodySmall!.copyWith(color: c.fg2)),
          const SizedBox(height: AppSpacing.xs),
          MergeSemantics(
            child: Semantics(
              hint: plans.length > 1
                  ? l10n.expertSubscribeToPlan(expert.name, plan.name)
                  : l10n.expertSubscribeTo(expert.name),
              child: AppButton.secondary(
                label: l10n.expertSubscribe,
                icon: Icons.add_rounded,
                expand: true,
                compact: true,
                onPressed: () => showSubscribeSheet(context, expert, plan: plan),
              ),
            ),
          ),
        ],
      ],
    );
  }
}
