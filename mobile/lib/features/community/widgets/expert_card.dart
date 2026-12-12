import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../l10n/app_localizations.dart';
import '../../../models/user_model.dart';
import '../../profile/widgets/profile_identity_card.dart';
import '../models/expert.dart';
import '../models/post.dart';
import '../view_models/expert_subscriptions_view_model.dart';
import 'plan_card.dart';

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

/// شرائح الأسواق (عقدة semantics وحدة: "Markets: Gold, Forex")
class ExpertMarketChips extends StatelessWidget {
  const ExpertMarketChips({super.key, required this.expert});

  final Expert expert;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final markets = [for (final m in expert.markets) expertMarketName(l10n, m)];
    if (markets.isEmpty) return const SizedBox.shrink();
    return Semantics(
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
                child: Text(m, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
              ),
            ),
        ],
      ),
    );
  }
}

/// سطر صغير بأيقونة (اللغات، وقت الرد، المشتركين)
class _InfoLine extends StatelessWidget {
  const _InfoLine({required this.icon, required this.value, required this.semantics});

  final IconData icon;
  final String value;
  final String semantics;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return Semantics(
      label: semantics,
      excludeSemantics: true,
      child: Padding(
        padding: const EdgeInsets.only(top: AppSpacing.xs),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, size: AppSizes.iconSm, color: c.fg3),
            const SizedBox(width: AppSpacing.xs),
            Expanded(child: Text(value, style: context.textTheme.bodySmall!.copyWith(color: c.fg2))),
          ],
        ),
      ),
    );
  }
}

/// شارة "Subscribed" بالقائمة (أيقونة + كلمة، ذهبي = اختيار)
class _SubscribedPill extends StatelessWidget {
  const _SubscribedPill();

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return DecoratedBox(
      decoration: BoxDecoration(color: c.accentSoft, borderRadius: AppRadii.pillAll),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs / 2),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.check_circle_rounded, size: AppSizes.iconSm, color: c.accent),
            const SizedBox(width: AppSpacing.xxs),
            Flexible(
              child: Text(
                AppLocalizations.of(context)!.expertSubscribed,
                style: context.textTheme.labelMedium!.copyWith(color: c.accent),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// "From 9.99 USD / month · 7-day free trial" (من `cheapest_plan`؛ التجربة بس لما > 0)
String? expertFromLine(BuildContext context, Expert expert) {
  final plan = expert.plan;
  if (plan == null) return null;
  final l10n = AppLocalizations.of(context)!;
  final from = l10n.planFrom(planPriceLine(context, plan));
  return plan.trialDays > 0 ? '$from · ${l10n.planTrialShort(plan.trialDays)}' : from;
}

/// R8b: بطاقة خبير بالقائمة: الصورة، الاسم + Expert، النبذة (سطرين)، الأسواق،
/// "From … · 7-day free trial"، سهم. "Subscribed" لما في اشتراك فعّال (من
/// `GET /me/subscriptions` بس). الاشتراك نفسه من الملف (كبسة على البطاقة).
class ExpertCard extends ConsumerWidget {
  const ExpertCard({super.key, required this.expert});

  final Expert expert;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final own = ref.watch(isOwnExpertProvider(expert.id));
    final subscribed =
        !own && (ref.watch(expertSubscriptionProvider(expert.id)).valueOrNull?.isEntitled ?? false);
    final from = expertFromLine(context, expert);
    return AppCard(
      // R6c: الخبير بيفتح ملفه → لوحته (الملف متل ما بيشوفه المتداول من اللوحة)
      onTap: () => own ? context.pushExpertDashboard() : context.pushExpertDetail(expert.id),
      semanticLabel: own ? '${expert.name}. ${l10n.expertDashboard}' : l10n.expertOpenProfile(expert.name),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(child: ProfileAvatar(name: expert.name, path: null, size: 48)),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Wrap(
                  spacing: AppSpacing.xs,
                  runSpacing: AppSpacing.xxs,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text(expert.name, style: text.titleMedium),
                    const RoleBadge(role: UserRole.expert),
                    if (subscribed) const _SubscribedPill(),
                  ],
                ),
                if (expert.headline.isNotEmpty) ...[
                  const SizedBox(height: AppSpacing.xxs),
                  Text(
                    expert.headline,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: text.bodyMedium!.copyWith(color: c.fg),
                  ),
                ],
                if (expert.markets.isNotEmpty) ...[
                  const SizedBox(height: AppSpacing.xs),
                  ExpertMarketChips(expert: expert),
                ],
                if (from != null) ...[
                  const SizedBox(height: AppSpacing.xs),
                  Text(from, style: text.bodySmall!.copyWith(color: c.fg2)),
                ],
              ],
            ),
          ),
          const SizedBox(width: AppSpacing.xs),
          ExcludeSemantics(child: Icon(Icons.chevron_right_rounded, color: c.fg3, size: AppSizes.iconLg)),
        ],
      ),
    );
  }
}

/// R8b: بطاقة الملف بالتفاصيل: الصورة 64، الاسم (عنوان الشاشة للقارئ) + Expert،
/// النبذة، `bio` (بتنطوي بعد 4 أسطر + "More")، الأسواق، اللغات، وقت الرد (لما
/// موجود)، عدد المشتركين (لما > 0).
class ExpertProfileCard extends StatelessWidget {
  const ExpertProfileCard({super.key, required this.expert});

  final Expert expert;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;
    final languages = [for (final l in expert.languages) expertLanguageName(l10n, l)];
    final bio = plainPostText(expert.bio).trim();
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            children: [
              ExcludeSemantics(child: ProfileAvatar(name: expert.name, path: null, size: 64)),
              const SizedBox(width: AppSpacing.md),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    // الشريط فوق ما فيه عنوان: الاسم هون هو اسم الشاشة للقارئ
                    Semantics(
                      container: true,
                      header: true,
                      namesRoute: true,
                      child: Text(expert.name, style: text.titleLarge),
                    ),
                    const SizedBox(height: AppSpacing.xxs),
                    const RoleBadge(role: UserRole.expert),
                  ],
                ),
              ),
            ],
          ),
          if (expert.headline.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.md),
            Text(expert.headline, style: text.bodyLarge!.copyWith(color: c.fg)),
          ],
          if (bio.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.sm),
            ExpertBio(text: bio),
          ],
          if (expert.markets.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.md),
            ExpertMarketChips(expert: expert),
          ],
          if (languages.isNotEmpty)
            _InfoLine(
              icon: Icons.translate_rounded,
              value: languages.join(', '),
              semantics: l10n.expertLanguages(languages.join(', ')),
            ),
          if (expert.responseTimeHint case final hint?)
            _InfoLine(icon: Icons.schedule_rounded, value: hint, semantics: l10n.expertResponseTime(hint)),
          if (expert.subscribersCount > 0)
            _InfoLine(
              icon: Icons.group_outlined,
              value: l10n.expertSubscribers(expert.subscribersCount),
              semantics: l10n.expertSubscribers(expert.subscribersCount),
            ),
        ],
      ),
    );
  }
}

/// `bio` كنص عادي: أطول من 4 أسطر → مطوي + "More" / "Less" (48 dp)
class ExpertBio extends StatefulWidget {
  const ExpertBio({super.key, required this.text});

  final String text;

  static const int collapsedLines = 4;

  @override
  State<ExpertBio> createState() => _ExpertBioState();
}

class _ExpertBioState extends State<ExpertBio> {
  bool _expanded = false;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final style = context.textTheme.bodyMedium!.copyWith(color: context.colors.fg2);
    return LayoutBuilder(builder: (context, constraints) {
      final painter = TextPainter(
        text: TextSpan(text: widget.text, style: style),
        maxLines: ExpertBio.collapsedLines,
        textDirection: Directionality.of(context),
        textScaler: MediaQuery.textScalerOf(context),
      )..layout(maxWidth: constraints.maxWidth);
      final long = painter.didExceedMaxLines;
      painter.dispose();
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            widget.text,
            style: style,
            maxLines: long && !_expanded ? ExpertBio.collapsedLines : null,
            overflow: long && !_expanded ? TextOverflow.ellipsis : null,
          ),
          if (long)
            TextButton(
              style: TextButton.styleFrom(
                minimumSize: const Size(AppSizes.minTap, AppSizes.minTap),
                padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs),
              ),
              onPressed: () => setState(() => _expanded = !_expanded),
              child: Text(_expanded ? l10n.expertBioLess : l10n.expertBioMore),
            ),
        ],
      );
    });
  }
}
