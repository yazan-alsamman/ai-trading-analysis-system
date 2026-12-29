import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/models/market_models.dart';
import '../../strategy_lab/models/strategy_lab_models.dart';
import '../../strategy_lab/view_models/custom_strategies_providers.dart';
import '../../strategy_lab/view_models/strategy_lab_providers.dart';
import '../../strategy_lab/widgets/strategy_lab_text.dart';
import '../../strategy_lab/widgets/strategy_lab_widgets.dart';
import '../models/recommendation_models.dart';
import '../view_models/recommendations_providers.dart';
import 'recommendations_text.dart';

/// MOBILE-08: «استراتيجيات تناسب السوق الآن» (`/recommendations/strategies`) على
/// الذهب بإطار مختار: الترتيب بحد Wilson الأدنى، "السجل غير كافٍ" آخر شي. الضغط
/// على وحدة بيختارها (مع الإطار) بالمختبر وبيفتحه.
class StrategyFitsBlock extends ConsumerWidget {
  const StrategyFitsBlock({super.key});

  static void refresh(WidgetRef ref) => ref.invalidate(strategyFitsProvider);

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final timeframe = ref.watch(strategyFitTimeframeProvider);
    final fits = ref.watch(strategyFitsProvider(timeframe));

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        LabSectionTitle(l10n.recoFitTitle),
        Text(l10n.recoFitIntro, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
        const SizedBox(height: AppSpacing.xs),
        LabChipRow(
          label: l10n.timeframe,
          children: [
            for (final tf in kLabTimeframes)
              ChoiceChip(
                key: ValueKey('reco-fit-tf-${tf.apiValue}'),
                label: Text(tf.label, style: context.type.numSmall),
                selected: timeframe == tf,
                showCheckmark: false,
                materialTapTargetSize: MaterialTapTargetSize.padded,
                onSelected: (_) => ref.read(strategyFitTimeframeProvider.notifier).state = tf,
              ),
          ],
        ),
        const SizedBox(height: AppSpacing.sm),
        fits.when(
          skipLoadingOnRefresh: true,
          loading: () => LoadingRegion(
            child: Column(
              children: [
                for (var i = 0; i < 3; i++) ...[
                  if (i > 0) const SizedBox(height: AppSpacing.xs),
                  const Skeleton(height: AppSpacing.huge * 1.5, radius: AppRadii.card),
                ],
              ],
            ),
          ),
          error: (error, _) => RecommendationsInlineFailure(
            error: error,
            loadError: l10n.recoFitLoadError,
            onRetry: () => ref.invalidate(strategyFitsProvider(timeframe)),
          ),
          data: (list) => list.isEmpty
              ? Text(l10n.recoFitEmpty, style: context.textTheme.bodyMedium!.copyWith(color: c.fg2))
              : Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    for (final (i, fit) in list.indexed) ...[
                      if (i > 0) const SizedBox(height: AppSpacing.xs),
                      _FitRow(key: ValueKey('reco-fit-${fit.strategyKey}'), fit: fit, timeframe: timeframe),
                    ],
                  ],
                ),
        ),
      ],
    );
  }
}

class _FitRow extends ConsumerWidget {
  const _FitRow({super.key, required this.fit, required this.timeframe});

  final StrategyFit fit;
  final Timeframe timeframe;

  void _open(BuildContext context, WidgetRef ref) {
    final lab = ref.read(strategyLabSettingsProvider.notifier);
    lab.selectStrategy(fit.strategyKey);
    lab.setTimeframe(timeframe);
    context.pushStrategyLab();
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final units = UnitText(l10n);
    final name = fit.isCustom
        ? (ref.watch(myStrategyByKeyProvider(fit.strategyKey))?.name ?? fit.name)
        : strategyPlainName(l10n, fit.strategyKey, serverTitle: fit.name);
    final rank = units.number(fit.rank.toDouble(), decimals: 0);
    final track = fit.insufficientHistory
        ? [l10n.recoFitInsufficient, if (fit.trackRecord.hasHistory) trackRecordLine(l10n, fit.trackRecord)].join(' · ')
        : trackRecordLine(l10n, fit.trackRecord);
    final backtest = switch (fit.backtest?.totalReturnPct) {
      final v? => l10n.recoFitBacktest(units.signedPercent(v)),
      null => null,
    };

    return AppCard(
      onTap: () => _open(context, ref),
      semanticLabel: l10n.recoFitOpen,
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: Semantics(
        container: true,
        label: [
          l10n.recoFitRank(stripBidiIsolates(rank)),
          name,
          if (fit.alreadyActive) l10n.recoFitActive,
          stripBidiIsolates(track),
          if (backtest != null) stripBidiIsolates(backtest),
        ].join(', '),
        excludeSemantics: true,
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('#${fit.rank}', style: context.type.numSmall.copyWith(color: c.fg3), textDirection: TextDirection.ltr),
            const SizedBox(width: AppSpacing.sm),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Wrap(
                    spacing: AppSpacing.xs,
                    runSpacing: AppSpacing.xxs,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Text(name, style: text.titleSmall),
                      if (fit.alreadyActive) Text(l10n.recoFitActive, style: text.labelSmall!.copyWith(color: c.accent)),
                    ],
                  ),
                  Text(track, style: text.bodySmall!.copyWith(color: c.fg2)),
                  if (backtest != null) Text(backtest, style: text.bodySmall!.copyWith(color: c.fg3)),
                ],
              ),
            ),
            ExcludeSemantics(child: Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3)),
          ],
        ),
      ),
    );
  }
}
