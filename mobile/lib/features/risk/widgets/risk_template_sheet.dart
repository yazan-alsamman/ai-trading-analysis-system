import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../models/risk_templates.dart';
import '../view_models/risk_profile_providers.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-16: "البدء من قالب" بشاشة حدود المخاطرة. القائمة من `GET /risk/schema`
// (القيم من الخادم، الأسماء مترجمة)، والسؤال قبل الاستبدال مع قيم القالب.
// ═══════════════════════════════════════════════════════════

/// اسم القالب بلغة التطبيق (اسم جديد من الخادم = متل ما هو)
String riskTemplateName(AppLocalizations l10n, String name) => switch (name) {
      'conservative' => l10n.riskTemplateConservative,
      'balanced' => l10n.riskTemplateBalanced,
      'aggressive' => l10n.riskTemplateAggressive,
      _ => name,
    };

/// القيم الأساسية: المخاطرة لكل صفقة، الحدّين، والوقف (إذا معروف)
List<String> riskTemplateValues(AppLocalizations l10n, RiskTemplate template) {
  final u = UnitText(l10n);
  final stop = template.stop;
  return [
    l10n.riskTemplateValue(l10n.riskPerTradeLabel, u.percent(template.riskPerTradePct)),
    l10n.riskTemplateValue(l10n.riskDailyLabel, u.percent(template.dailyLossLimitPct)),
    l10n.riskTemplateValue(l10n.riskDrawdownLabel, u.percent(template.maxDrawdownPct)),
    if (stop != null)
      switch (stop) {
        RiskStopNone() => l10n.riskTemplateStopNone,
        RiskStopPercent(:final pct) => l10n.riskTemplateStopPercent(u.percent(pct)),
        RiskStopAtr(:final length, :final multiplier) =>
          l10n.riskTemplateStopAtr(u.number(multiplier), u.number(length.toDouble(), decimals: 0)),
        RiskStopSwing(:final lookback) => l10n.riskTemplateStopSwing(u.number(lookback.toDouble(), decimals: 0)),
      },
  ];
}

/// القائمة؛ بيرجع القالب يلي انختار (أو null)
Future<RiskTemplate?> showRiskTemplateSheet(BuildContext context) {
  AppHaptics.light();
  return showModalBottomSheet<RiskTemplate>(
    useRootNavigator: true,
    context: context,
    sheetAnimationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
    isScrollControlled: true,
    useSafeArea: true,
    showDragHandle: true,
    builder: (_) => const RiskTemplateSheet(),
  );
}

/// «استبدال الإعدادات الحالية بقيم هذا القالب؟» مع القيم
Future<bool> confirmRiskTemplate(BuildContext context, RiskTemplate template) async {
  final l10n = AppLocalizations.of(context)!;
  final text = context.textTheme;
  final c = context.colors;
  final ok = await showDialog<bool>(
    context: context,
    animationStyle: context.reduceMotion ? AnimationStyle.noAnimation : null,
    builder: (dialogContext) => AlertDialog(
      title: Text(l10n.riskTemplateConfirmTitle),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(riskTemplateName(l10n, template.name), style: text.titleSmall),
            const SizedBox(height: AppSpacing.xs),
            for (final value in riskTemplateValues(l10n, template))
              Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.xxs),
                child: Text(value, style: text.bodyMedium),
              ),
            const SizedBox(height: AppSpacing.sm),
            Text(l10n.riskTemplateConfirmKeep, style: text.bodySmall!.copyWith(color: c.fg2)),
          ],
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.of(dialogContext).pop(false), child: Text(l10n.cancel)),
        TextButton(onPressed: () => Navigator.of(dialogContext).pop(true), child: Text(l10n.riskTemplateReplace)),
      ],
    ),
  );
  return ok ?? false;
}

class RiskTemplateSheet extends ConsumerWidget {
  const RiskTemplateSheet({super.key});

  String _error(AppLocalizations l10n, Object error) {
    if (error is ApiException) {
      if (error.isOffline) return l10n.riskTemplatesOffline;
      if (error.statusCode == 503) return l10n.riskTemplatesOff;
      if (error.kind == ApiErrorKind.rateLimited) return apiErrorText(l10n, error);
    }
    return l10n.riskTemplatesLoadError;
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final gutter = AppSpacing.gutter(context);
    final state = ref.watch(riskTemplatesProvider);

    final List<Widget> body = state.when(
      skipLoadingOnRefresh: false,
      loading: () => [
        for (var i = 0; i < 3; i++) ...[
          const Skeleton(height: AppSpacing.huge, radius: AppRadii.field),
          const SizedBox(height: AppSpacing.sm),
        ],
      ],
      error: (error, _) {
        final offline = error is ApiException && error.isOffline;
        return [
          ErrorState(
            message: _error(l10n, error),
            onRetry: offline ? null : () => ref.invalidate(riskTemplatesProvider),
          ),
        ];
      },
      data: (data) => [
        for (final template in data.templates) ...[
          _TemplateTile(template: template, onTap: () => Navigator.of(context).pop(template)),
          const SizedBox(height: AppSpacing.sm),
        ],
      ],
    );

    return ListView(
      shrinkWrap: true,
      padding: EdgeInsetsDirectional.only(start: gutter, end: gutter, bottom: AppSpacing.xl),
      children: [
        Semantics(header: true, child: Text(l10n.riskTemplateStart, style: text.titleMedium)),
        const SizedBox(height: AppSpacing.xs),
        Text(l10n.riskTemplateSheetBody, style: text.bodySmall!.copyWith(color: c.fg2)),
        const SizedBox(height: AppSpacing.md),
        if (state.isLoading) LoadingRegion(child: Column(children: body)) else ...body,
      ],
    );
  }
}

class _TemplateTile extends StatelessWidget {
  const _TemplateTile({required this.template, required this.onTap});

  final RiskTemplate template;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final name = riskTemplateName(l10n, template.name);
    final values = riskTemplateValues(l10n, template);
    return Semantics(
      button: true,
      container: true,
      label: stripBidiIsolates([name, ...values].join('. ')),
      excludeSemantics: true,
      onTap: onTap,
      child: AppCard(
        onTap: onTap,
        child: Row(
          children: [
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(name, style: text.titleSmall),
                  const SizedBox(height: AppSpacing.xxs),
                  for (final value in values) Text(value, style: text.bodySmall!.copyWith(color: c.fg2)),
                ],
              ),
            ),
            const SizedBox(width: AppSpacing.sm),
            Icon(Icons.chevron_right_rounded, size: AppSizes.iconSm, color: c.fg3),
          ],
        ),
      ),
    );
  }
}
