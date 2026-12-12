import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../app/shell/widgets/back_to_home_button.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../l10n/app_localizations.dart';
import '../../coach/data/coach_repository.dart';
import '../widgets/ai_setups_section.dart';

/// تبويب "Signals" = بيانات حقيقية بس (R7a2، قرار المستخدم 2026-12-12): الـ AI
/// setups تبع XAU/USD (كرت الرأس، الحالي، الأداء، السابقة). إشارات الطرق
/// المحاكاة (EUR/USD، GBP/USD، USD/JPY)، كرت الـ Strategy، زر "Request analysis"،
/// سطر دقة النموذج (Insights) ومدخل AI insights **مخفيين من هون** (كودهم باقي،
/// Home وشاشات الأدوات المحاكاة متل ما هي). السحب للتحديث بيحدّث الأقسام.
class SignalsScreen extends ConsumerWidget {
  const SignalsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    // C1: كرت المدرّب بس لما الخادم يقول الميزة شغّالة (مطفية / مش معروفة = مخفي)
    final coachOn = ref.watch(coachAvailableProvider).valueOrNull ?? false;

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: RefreshIndicator(
          // فشل قسم بيضل بقسمه (رسالته + Try again)، فما في snackbar هون
          onRefresh: () {
            ref.invalidate(coachScenariosProvider);
            return AiSetupsSection.refresh(ref);
          },
          color: context.colors.accent,
          child: CustomScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            slivers: [
              SliverToBoxAdapter(child: TabHeader(title: l10n.navSignals)),
              SliverPadding(
                padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, 0),
                sliver: const AiSetupsSection(),
              ),
              if (coachOn)
                SliverPadding(
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, 0),
                  sliver: const SliverToBoxAdapter(child: CoachLink()),
                ),
              SliverPadding(
                padding: EdgeInsets.fromLTRB(gutter, AppSpacing.lg, gutter, AppSpacing.xxl),
                sliver: const SliverToBoxAdapter(child: NotAdviceNotice()),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// مدخل AI insights (النطاق المعتاد لليوم، الـ rule-based setups، إشارات TRIAD).
/// R7a2: مخفي من تبويب Signals (محفوظ لبعدين، HANDOFF "hidden, kept for later").
class AiInsightsLink extends StatelessWidget {
  const AiInsightsLink({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return AppCard(
      onTap: context.pushAiInsights,
      semanticLabel: l10n.aiInsightsOpen,
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: Row(
        children: [
          ExcludeSemantics(child: Icon(Icons.auto_awesome_outlined, size: AppSizes.iconMd, color: c.accent)),
          const SizedBox(width: AppSpacing.sm),
          Expanded(child: Text(l10n.aiInsightsTitle, style: context.textTheme.titleSmall)),
          ExcludeSemantics(child: Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3)),
        ],
      ),
    );
  }
}

/// مدخل المدرّب التدريبي: مواقف تاريخية صعبة على الذهب، درجة من 100 وتقرير
class CoachLink extends StatelessWidget {
  const CoachLink({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return AppCard(
      onTap: context.pushCoach,
      semanticLabel: l10n.coachOpen,
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: Row(
        children: [
          ExcludeSemantics(child: Icon(Icons.school_outlined, size: AppSizes.iconMd, color: c.accent)),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(l10n.coachTitle, style: context.textTheme.titleSmall),
                Text(l10n.coachLinkHint, style: context.textTheme.bodySmall),
              ],
            ),
          ),
          ExcludeSemantics(child: Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3)),
        ],
      ),
    );
  }
}
