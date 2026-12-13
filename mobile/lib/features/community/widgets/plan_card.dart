import 'package:flutter/material.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../models/expert_plan.dart';

// ═══════════════════════════════════════════════════════════
// R8b: خطة الاشتراك (بطاقة بالملف، نفس الصيغة بالـ sheet وسطر القائمة)
// ═══════════════════════════════════════════════════════════
//
// السعر الكبير بالبطاقة = "9.99 USD" (رمز، معزول LTR بالعربي) و"/ month" أصغر.
// R9b: السعر بالنص الجاري (الزر، التجربة، "From …"، المشتركين) من قالب
// UnitText: "9.99 USD / month" / "9.99 دولار / شهر".
// المزايا من `perks` تبع الخادم بس (ما في = ما في قائمة).

final RegExp _thousands = RegExp(r'\B(?=(\d{3})+(?!\d))');

/// رقم السعر: "9.99" / "29" (عدد صحيح بدون .00) / "1,200.50"
String planNumber(double price) {
  final fixed = price.abs().toStringAsFixed(2);
  final parts = fixed.split('.');
  final whole = parts.first.replaceAll(_thousands, ',');
  return parts.last == '00' ? whole : '$whole.${parts.last}';
}

/// "9.99 USD" / "29 USD" / "1,200.50 EUR" (الرمز، للخانة الكبيرة)
String planAmount(double price, String currency) => '${planNumber(price)} $currency';

/// "9.99 USD" بالخانة الكبيرة (معزول كله بالعربي)
String planAmountLabel(BuildContext context, ExpertPlan plan) =>
    UnitText(AppLocalizations.of(context)!).iso(planAmount(plan.price, plan.currency));

/// R9b: سعر بالنص الجاري: "9.99 USD / month" / "9.99 دولار / شهر"؛ بلا فترة = "9.99 USD"
String priceLine(AppLocalizations l10n, double price, String currency, PlanInterval? interval) {
  final u = UnitText(l10n);
  return interval == null
      ? u.moneyFormatted(planNumber(price), currency)
      : u.pricePer(planNumber(price), currency, monthly: interval == PlanInterval.month);
}

/// "/ month" · "/ year"
String planIntervalLabel(AppLocalizations l10n, ExpertPlan plan) =>
    plan.interval == PlanInterval.month ? l10n.planPerMonth : l10n.planPerYear;

/// "9.99 USD / month" / "9.99 دولار / شهر"
String planPriceLine(BuildContext context, ExpertPlan plan) =>
    priceLine(AppLocalizations.of(context)!, plan.price, plan.currency, plan.interval);

/// للقارئ: "9.99 USD per month" / "9.99 دولار شهريًا"
String planPriceSpoken(BuildContext context, ExpertPlan plan) {
  final l10n = AppLocalizations.of(context)!;
  final amount = stripBidiIsolates(UnitText(l10n).moneyFormatted(planNumber(plan.price), plan.currency));
  return plan.interval == PlanInterval.month ? l10n.planPriceSpokenMonth(amount) : l10n.planPriceSpokenYear(amount);
}

/// "Free for 7 days, then 9.99 USD / month" (null = ما في تجربة)
String? planTrialLine(BuildContext context, ExpertPlan plan) => plan.trialDays > 0
    ? AppLocalizations.of(context)!.planTrialThen(plan.trialDays, planPriceLine(context, plan))
    : null;

/// اسم ميزة معروفة (null = مفتاح ما منعرفه: ما بينعرض)
String? planPerkName(AppLocalizations l10n, String perk) => switch (perk) {
      'premium_posts' => l10n.perkPremiumPosts,
      'chat' => l10n.perkChat,
      'signals_feed' => l10n.perkSignalsFeed,
      _ => null,
    };

List<String> _perkNames(AppLocalizations l10n, ExpertPlan plan) => [
      for (final perk in plan.enabledPerks)
        if (planPerkName(l10n, perk) case final name?) name,
    ];

/// زر الخطة: تجربة → "Start 7-day free trial"؛ بدونها → "Subscribe · 29 USD / month"
String planButtonLabel(BuildContext context, ExpertPlan plan) {
  final l10n = AppLocalizations.of(context)!;
  return plan.trialDays > 0 ? l10n.planStartTrial(plan.trialDays) : l10n.planSubscribeFor(planPriceLine(context, plan));
}

/// الخطة يلي زرها primary (وحدة بس بالشاشة): أول خطة فيها تجربة، وإلا
/// الأرخص (الخطط مرتّبة الأرخص أول). -1 = ما في خطط.
int primaryPlanIndex(List<ExpertPlan> plans) {
  if (plans.isEmpty) return -1;
  final trial = plans.indexWhere((p) => p.trialDays > 0);
  return trial >= 0 ? trial : 0;
}

/// البطاقة كعقدة وحدة: "Gold Starter, 9.99 USD per month, 7 days free, includes subscriber posts"
String planSemanticsLabel(BuildContext context, ExpertPlan plan, {bool yourPlan = false}) {
  final l10n = AppLocalizations.of(context)!;
  final perks = _perkNames(l10n, plan);
  return [
    plan.name,
    planPriceSpoken(context, plan),
    if (plan.trialDays > 0) l10n.planTrialPill(plan.trialDays),
    if (perks.isNotEmpty) l10n.planIncludes(perks.map((p) => p.toLowerCase()).join(', ')),
    if (plan.description.isNotEmpty) plan.description,
    if (yourPlan) l10n.planYourPlan,
  ].join(', ');
}

/// السعر: "9.99 USD" كبير (أرقام mono) + "/ month" أصغر
class PlanPriceText extends StatelessWidget {
  const PlanPriceText({super.key, required this.plan, this.large = true});

  final ExpertPlan plan;
  final bool large;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    return Text.rich(
      TextSpan(children: [
        TextSpan(
          text: planAmountLabel(context, plan),
          style: (large ? context.type.numLarge : context.type.num).copyWith(color: c.fg),
        ),
        TextSpan(text: ' ${planIntervalLabel(l10n, plan)}', style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
      ]),
    );
  }
}

/// شارة ذهبية "7 days free" (ذهبي = الهوية/الاختيار)
class PlanTrialPill extends StatelessWidget {
  const PlanTrialPill({super.key, required this.days});

  final int days;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return DecoratedBox(
      decoration: BoxDecoration(color: c.accentSoft, borderRadius: AppRadii.pillAll),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.sm, vertical: AppSpacing.xxs),
        child: Text(
          AppLocalizations.of(context)!.planTrialPill(days),
          style: context.textTheme.labelMedium!.copyWith(color: c.accent),
        ),
      ),
    );
  }
}

/// "What you get" + المزايا بعلامة ✓ (من `perks` تبع الخادم بس؛ فاضية = ولا شي)
class PlanPerksList extends StatelessWidget {
  const PlanPerksList({super.key, required this.plan, this.padding = const EdgeInsets.only(top: AppSpacing.md)});

  final ExpertPlan plan;
  final EdgeInsetsGeometry padding;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final perks = _perkNames(l10n, plan);
    if (perks.isEmpty) return const SizedBox.shrink();
    final c = context.colors;
    final text = context.textTheme;
    return Padding(
      padding: padding,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(l10n.planWhatYouGet, style: text.labelMedium!.copyWith(color: c.fg2)),
          for (final perk in perks)
            Padding(
              padding: const EdgeInsets.only(top: AppSpacing.xs),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Icon(Icons.check_rounded, size: AppSizes.iconMd, color: c.accent),
                  const SizedBox(width: AppSpacing.xs),
                  Expanded(child: Text(perk, style: text.bodyMedium!.copyWith(color: c.fg))),
                ],
              ),
            ),
        ],
      ),
    );
  }
}

/// شو بيظهر تحت البطاقة
enum PlanCardAction {
  /// زر الاشتراك
  subscribe,

  /// "Your plan" (الخطة المشترك فيها)
  yourPlan,

  /// ولا شي (مشترك بخطة تانية، أو ملفك إنت)
  none,

  /// الحالة لسّا عم تنقرا: مكان الزر محجوز
  loading,
}

/// بطاقة خطة بملف الخبير: الاسم، السعر، شارة التجربة، الوصف (نص الخادم)،
/// "What you get"، وتحت الزر (primary لخطة وحدة بس) أو "Your plan".
class PlanCard extends StatelessWidget {
  const PlanCard({
    super.key,
    required this.plan,
    required this.action,
    this.primary = false,
    this.onSubscribe,
    this.subscribeHint,
  });

  final ExpertPlan plan;
  final PlanCardAction action;
  final bool primary;
  final VoidCallback? onSubscribe;

  /// للقارئ: "Subscribe to Lina, plan Gold desk"
  final String? subscribeHint;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final text = context.textTheme;
    final l10n = AppLocalizations.of(context)!;
    final yourPlan = action == PlanCardAction.yourPlan;

    final content = Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Wrap(
          spacing: AppSpacing.xs,
          runSpacing: AppSpacing.xs,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            Text(plan.name, style: text.titleMedium!.copyWith(fontWeight: FontWeight.w700)),
            if (plan.trialDays > 0) PlanTrialPill(days: plan.trialDays),
          ],
        ),
        const SizedBox(height: AppSpacing.xs),
        PlanPriceText(plan: plan),
        if (plan.description.isNotEmpty) ...[
          const SizedBox(height: AppSpacing.xs),
          Text(plan.description, style: text.bodyMedium!.copyWith(color: c.fg2)),
        ],
        PlanPerksList(plan: plan),
      ],
    );

    final Widget? footer = switch (action) {
      PlanCardAction.subscribe => MergeSemantics(
          child: Semantics(
            hint: subscribeHint,
            child: primary
                ? AppButton(label: planButtonLabel(context, plan), expand: true, onPressed: onSubscribe)
                : AppButton.secondary(label: planButtonLabel(context, plan), expand: true, onPressed: onSubscribe),
          ),
        ),
      PlanCardAction.yourPlan => ExcludeSemantics(
          child: ConstrainedBox(
            constraints: const BoxConstraints(minHeight: AppSizes.minTap),
            child: Row(
              children: [
                Icon(Icons.check_circle_rounded, size: AppSizes.iconMd, color: c.accent),
                const SizedBox(width: AppSpacing.xs),
                Expanded(child: Text(l10n.planYourPlan, style: text.labelLarge!.copyWith(color: c.fg))),
              ],
            ),
          ),
        ),
      PlanCardAction.loading => const Skeleton(height: AppSizes.buttonHeight, radius: AppRadii.pillAll),
      PlanCardAction.none => null,
    };

    return AppCard(
      highlight: yourPlan,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(
            container: true,
            label: planSemanticsLabel(context, plan, yourPlan: yourPlan),
            excludeSemantics: true,
            child: content,
          ),
          if (footer != null) ...[
            const SizedBox(height: AppSpacing.md),
            footer,
          ],
        ],
      ),
    );
  }
}
