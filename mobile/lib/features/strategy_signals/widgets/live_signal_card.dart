import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/direction_badge.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/data/market_status.dart';
import '../../signals/widgets/ai_setup_widgets.dart';
import '../models/strategy_signals_models.dart';
import 'strategy_signals_text.dart';

/// MOBILE-07: إشارة حية وحدة: الاستراتيجية، الاتجاه، الإطار، الوقت (توقيت الجهاز)،
/// السعر، وخطتها إذا في (الدخول / الوقف / الأهداف، الحجم، المخاطرة، R:R).
class LiveSignalCard extends ConsumerWidget {
  const LiveSignalCard({
    super.key,
    required this.signal,
    this.plan,
    this.highlighted = false,
    this.highlightLabel,
    this.plansFailed = false,
  });

  final LiveSignal signal;
  final SignalPlan? plan;

  /// الإشارة يلي فتحها الإشعار
  final bool highlighted;

  /// MOBILE-08: نص التمييز (null = "من الإشعار")
  final String? highlightLabel;

  /// الخطط ما انحمّلت (ما منقول "ما في خطة" وهي ممكن موجودة)
  final bool plansFailed;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final precision = ref.watch(livePrecisionByInstrumentIdProvider)[signal.instrumentId] ?? 2;
    final symbol = ref.watch(liveSymbolByInstrumentIdProvider)[signal.instrumentId];
    final strategy = liveStrategyName(l10n, ref, signal.strategyKey);
    final direction = signal.side == LiveSignalSide.buy ? SignalDirection.long : SignalDirection.short;
    final tf = signal.timeframe?.label ?? signal.timeframeRaw;
    final time = liveSignalTime(context, signal.barTime, now: ref.read(marketNowProvider)());
    final price = aiPrice(signal.price, precision);

    return AppCard(
      highlight: highlighted,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          if (highlighted) ...[
            Text(highlightLabel ?? l10n.ssFromNotification, style: text.labelSmall!.copyWith(color: c.accent)),
            const SizedBox(height: AppSpacing.xxs),
          ],
          Semantics(
            container: true,
            label: [
              strategy,
              direction.label(l10n),
              if (symbol != null) symbol,
              '${l10n.timeframe} $tf',
              time,
              '${l10n.ssPrice} $price',
            ].join(', '),
            excludeSemantics: true,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Expanded(child: Text(strategy, style: text.titleSmall)),
                    const SizedBox(width: AppSpacing.xs),
                    DirectionBadge(direction),
                  ],
                ),
                const SizedBox(height: AppSpacing.xxs),
                Wrap(
                  crossAxisAlignment: WrapCrossAlignment.center,
                  spacing: AppSpacing.xs,
                  children: [
                    if (symbol != null) Text(symbol, style: context.type.numSmall.copyWith(color: c.fg2), textDirection: TextDirection.ltr),
                    Text(tf, style: context.type.numSmall.copyWith(color: c.fg2), textDirection: TextDirection.ltr),
                    Text(time, style: text.labelMedium!.copyWith(color: c.fg3)),
                  ],
                ),
                const SizedBox(height: AppSpacing.xs),
                // Wrap: بالخط الكبير الرقم بينزل تحت الكلمة بدل ما يطلع برّا
                Wrap(
                  crossAxisAlignment: WrapCrossAlignment.center,
                  spacing: AppSpacing.xs,
                  children: [
                    Text(l10n.ssPrice, style: text.labelMedium!.copyWith(color: c.fg2)),
                    Text(price, style: context.type.num.copyWith(color: c.fg), textDirection: TextDirection.ltr),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.sm),
          Divider(height: AppSizes.hairline, thickness: AppSizes.hairline, color: c.hairline),
          const SizedBox(height: AppSpacing.sm),
          if (plan case final p?)
            _PlanView(plan: p.plan, precision: precision)
          else if (!plansFailed)
            Text(l10n.ssNoPlan, style: text.bodySmall!.copyWith(color: c.fg2)),
        ],
      ),
    );
  }
}

class _PlanView extends StatelessWidget {
  const _PlanView({required this.plan, required this.precision});

  final TradePlan plan;
  final int precision;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final units = UnitText(l10n);
    final first = plan.targets.firstOrNull;
    final multi = plan.targets.length > 1;
    final currency = plan.currency ?? 'USD';

    final tiles = <StatTileData>[
      if (plan.lots case final lots? when plan.lotsFeasible != false)
        StatTileData(icon: Icons.scale_outlined, value: units.lotsValue(lots), label: l10n.ssLots, spoken: stripBidiIsolates(units.lots(lots)))
      else if (plan.lots == null && plan.quantity != null)
        StatTileData(
          icon: Icons.scale_outlined,
          value: units.number(plan.quantity!, decimals: 2),
          label: l10n.ssQuantity,
          spoken: '${l10n.ssQuantity} ${stripBidiIsolates(units.number(plan.quantity!, decimals: 2))}',
        ),
      if (plan.riskAmount case final risk?)
        StatTileData(
          icon: Icons.shield_outlined,
          value: units.moneyCode(risk, currency),
          label: plan.riskPct == null ? l10n.ssRisk : l10n.ssRiskPct(units.percent(plan.riskPct!)),
          spoken: stripBidiIsolates([l10n.ssRisk, units.money(risk, currency), if (plan.riskPct != null) units.percent(plan.riskPct!)].join(' ')),
        ),
      if (plan.rr case final rr?)
        StatTileData(icon: Icons.balance_outlined, value: aiRiskReward(rr), label: l10n.riskRewardLabel, spoken: '${l10n.riskRewardLabel} ${aiRiskReward(rr)}'),
    ];

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(header: true, child: Text(l10n.ssPlanTitle, style: text.labelLarge)),
        const SizedBox(height: AppSpacing.xs),
        LevelsRow(cells: [
          if (plan.entryRef case final v?) (l10n.zoneEntry, aiPrice(v, precision), c.accent),
          if (plan.stop case final v?) (l10n.zoneStop, aiPrice(v, precision), c.down),
          if (first != null) (multi ? l10n.ssTargetN('1') : l10n.zoneTarget, aiPrice(first.price, precision), c.up),
        ]),
        for (final (i, t) in plan.targets.indexed.skip(1))
          AiLevelLine(label: l10n.ssTargetN('${i + 1}'), value: aiPrice(t.price, precision), marker: c.up),
        if (tiles.isNotEmpty) ...[
          const SizedBox(height: AppSpacing.sm),
          StatTiles(tiles: tiles),
        ],
        if (plan.invalidReason case final reason?) ...[
          const SizedBox(height: AppSpacing.xs),
          AiNoteLine(icon: Icons.info_outline_rounded, text: planInvalidText(l10n, reason), iconColor: c.danger),
        ],
        if (plan.accountSize case final size?) ...[
          const SizedBox(height: AppSpacing.xs),
          Text(l10n.ssSizedFor(units.money(size, currency, decimals: 0)), style: text.bodySmall!.copyWith(color: c.fg3)),
        ],
      ],
    );
  }
}
