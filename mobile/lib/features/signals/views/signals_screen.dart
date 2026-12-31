import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../app/shell/widgets/back_to_home_button.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../l10n/app_localizations.dart';
import '../../apex/view_models/apex_providers.dart';
import '../../coach/data/coach_repository.dart';
import '../../recommendations/widgets/recommendations_section.dart';
import '../../strategy_lab/widgets/strategy_lab_card.dart';
import '../../trader_report/data/trader_report_repository.dart';
import '../../trader_report/widgets/trader_report_link.dart';
import '../../triad/widgets/triad_section.dart';
import '../widgets/ai_setups_section.dart';
import '../../paper/widgets/paper_parts.dart';

/// تبويب "Signals" = بيانات حقيقية بس (R7a2؛ G1: التطبيق ذهب بس). الترتيب: كرت
/// الذهب ← الـ setup الحالي ← AI performance ← «مقترحات لك» (MOBILE-08) ← Strategy
/// lab (R7c، مدخل واحد بس) ← Past setups ← «تحليل صفقاتي» ← المدرّب ← حساب التدريب
/// ← TRIAD ← تنبيه "مش نصيحة". السحب للتحديث بيحدّث الأقسام.
class SignalsScreen extends ConsumerWidget {
  const SignalsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    // C1: كرت المدرّب بس لما الخادم يقول الميزة شغّالة (مطفية / مش معروفة = مخفي)
    final coachOn = ref.watch(coachAvailableProvider).valueOrNull ?? false;
    final apexOn = ref.watch(apexAvailableProvider).valueOrNull ?? false;
    // MOBILE-TRADER-REPORT: ظاهر بالـ release افتراضيًا؛ TRADER_REPORT_ENABLED=false بيخفيه (debug دايمًا ظاهر)
    final traderReportOn = ref.watch(traderReportEnabledProvider);

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: RefreshIndicator(
          // فشل قسم بيضل بقسمه (رسالته + Try again)، فما في snackbar هون
          onRefresh: () {
            ref.invalidate(apexOverviewProvider);
            ref.invalidate(coachScenariosProvider);
            StrategyLabSection.refresh(ref);
            return Future.wait([AiSetupsSection.refresh(ref), RecommendationsSection.refresh(ref)]);
          },
          color: context.colors.accent,
          child: CustomScrollView(
            physics: const AlwaysScrollableScrollPhysics(),
            slivers: [
              SliverToBoxAdapter(child: TabHeader(title: l10n.navSignals)),
              SliverPadding(
                padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, 0),
                sliver: AiSetupsSection(
                  // FINAL-APEX: كرت GOLD APEX تحت كرت الذهب مباشرة (الكرت نفسه ما تغيّر)
                  afterHeader: [
                    if (apexOn)
                      const SliverPadding(
                        padding: EdgeInsets.only(top: AppSpacing.md),
                        sliver: SliverToBoxAdapter(child: _ApexHubLink(key: ValueKey('apex-hub-link'))),
                      ),
                  ],
                  afterPerformance: const [
                    // MOBILE-08: «مقترحات لك» مباشرة بعد "AI performance" وقبل Strategy lab
                    SliverToBoxAdapter(
                      child: Padding(padding: EdgeInsets.only(top: AppSpacing.lg), child: RecommendationsSection()),
                    ),
                    // R7c: "Strategy lab" (قواعد ثابتة، مش AI) قبل "Past setups"
                    SliverToBoxAdapter(child: StrategyLabSection(key: ValueKey('strategy-lab'))),
                  ],
                ),
              ),
              if (traderReportOn)
                SliverPadding(
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, 0),
                  sliver: const SliverToBoxAdapter(child: TraderReportLink()),
                ),
              if (coachOn)
                SliverPadding(
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.md, gutter, 0),
                  sliver: const SliverToBoxAdapter(child: CoachLink()),
                ),
              // MOBILE-PAPER: حساب التدريب، تحت كرت المدرّب مباشرة وبنفس شكله
              const PracticeAccountSliver(),
              // MOBILE-TRIAD: صفقات TRIAD (حساب تجريبي)، مخفي لما `/triad/status` يرد 403
              const TriadSection(),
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

/// مدخل GOLD APEX v5.06 — الإشارات الحية، اللوت الشخصي، Multi-TP، والرادار
class _ApexHubLink extends StatelessWidget {
  const _ApexHubLink({super.key});

  @override
  Widget build(BuildContext context) {
    final ar = Localizations.localeOf(context).languageCode == 'ar';
    final c = context.colors;
    return AppCard(
      highlight: true,
      onTap: context.pushApex,
      semanticLabel: 'GOLD APEX v5.06',
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: Row(
        children: [
          ExcludeSemantics(child: Icon(Icons.auto_awesome_outlined, size: AppSizes.iconMd, color: c.accent)),
          const SizedBox(width: AppSpacing.sm),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('GOLD APEX v5.06', style: context.textTheme.titleSmall),
                Text(
                  ar
                      ? 'إشارات حية · اللوت الشخصي · Multi-TP · رادار What-If'
                      : 'Live Signals · Personal Lot · Multi-TP · What-If Radar',
                  style: context.textTheme.bodySmall,
                ),
              ],
            ),
          ),
          ExcludeSemantics(child: Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.accent)),
        ],
      ),
    );
  }
}
