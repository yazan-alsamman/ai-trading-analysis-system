import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/direction_badge.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/data/market_status.dart';
import '../../signals/view_models/ai_setups_view_model.dart';
import '../../signals/widgets/ai_setup_widgets.dart';
import '../../strategy_signals/models/strategy_signals_models.dart';
import '../../strategy_signals/widgets/strategy_signals_text.dart';
import '../models/recommendation_models.dart';
import 'recommendations_text.dart';

/// MOBILE-08: اقتراح واحد: شو هو (AI setup أو إشارة استراتيجية مفعّلة)، الاتجاه،
/// الدخول / الوقف / الهدف، الدرجة كشريط، سطر السجل، الأسباب، والحجم المخزّن (أو
/// "احسب الحجم" لـ AI setup ما انحسب). الضغط بيفتح تفاصيل الـ setup أو الإشارة.
/// [compact] (قسم التبويب): شو هو + الاتجاه + الدرجة + سطر السجل بس.
class RecommendationCard extends ConsumerWidget {
  const RecommendationCard({super.key, required this.item, this.compact = false});

  final Recommendation item;
  final bool compact;

  bool get _ai => item.source == RecommendationSource.ai;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final precision = ref.watch(livePrecisionByInstrumentIdProvider)[item.instrumentId] ?? 2;
    final title = _ai ? l10n.aiSetupBadge : liveStrategyName(l10n, ref, item.strategyKey);
    final direction = item.side == LiveSignalSide.buy ? SignalDirection.long : SignalDirection.short;
    final tf = item.timeframe?.label ?? item.timeframeRaw;
    final time = liveSignalTime(context, item.generatedAt, now: ref.read(marketNowProvider)());
    final track = trackRecordLine(l10n, item.trackRecord);

    // المستويات: خطة الإشارة المخزّنة، أو أسعار الـ AI setup (المعروف / الحي / `/predictions`)
    final List<(String, String, Color)> levels;
    if (compact) {
      levels = const [];
    } else if (_ai) {
      final setup = ref.watch(aiSetupDetailProvider(item.targetId)).valueOrNull;
      levels = [
        if (setup?.entry case final v?) (l10n.zoneEntry, aiPrice(v, precision), c.accent),
        if (setup?.sl case final v?) (l10n.zoneStop, aiPrice(v, precision), c.down),
        if (setup?.tp case final v?) (l10n.zoneTarget, aiPrice(v, precision), c.up),
      ];
    } else {
      final plan = item.signalPlan;
      final first = plan?.targets.firstOrNull;
      levels = [
        if (plan?.entryRef case final v?) (l10n.zoneEntry, aiPrice(v, precision), c.accent),
        if (plan?.stop case final v?) (l10n.zoneStop, aiPrice(v, precision), c.down),
        if (first != null) (l10n.zoneTarget, aiPrice(first.price, precision), c.up),
      ];
    }
    final reasons = compact ? const <String>[] : [for (final r in item.scoreReasons) if (scoreReasonText(l10n, r) case final t?) t];

    return AppCard(
      onTap: () => _ai ? context.pushAiSetup(item.targetId) : context.pushStrategySignals(signalId: item.targetId),
      semanticLabel: _ai ? l10n.aiSetupOpenHint : l10n.recoOpenSignal,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(
            container: true,
            label: [
              if (!_ai) l10n.recoSourceStrategy,
              title,
              direction.label(l10n),
              if (item.symbol.isNotEmpty) item.symbol,
              '${l10n.timeframe} $tf',
              time,
            ].join(', '),
            excludeSemantics: true,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (!_ai) Text(l10n.recoSourceStrategy, style: text.labelSmall!.copyWith(color: c.fg3)),
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    if (_ai) ...[
                      ExcludeSemantics(child: Icon(Icons.auto_awesome_rounded, size: AppSizes.iconSm, color: c.forecast)),
                      const SizedBox(width: AppSpacing.xxs),
                    ],
                    Expanded(child: Text(title, style: text.titleSmall)),
                    const SizedBox(width: AppSpacing.xs),
                    DirectionBadge(direction),
                  ],
                ),
                const SizedBox(height: AppSpacing.xxs),
                Wrap(
                  crossAxisAlignment: WrapCrossAlignment.center,
                  spacing: AppSpacing.xs,
                  children: [
                    if (item.symbol.isNotEmpty)
                      Text(item.symbol, style: context.type.numSmall.copyWith(color: c.fg2), textDirection: TextDirection.ltr),
                    Text(tf, style: context.type.numSmall.copyWith(color: c.fg2), textDirection: TextDirection.ltr),
                    Text(time, style: text.labelMedium!.copyWith(color: c.fg3)),
                  ],
                ),
              ],
            ),
          ),
          if (levels.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.sm),
            LevelsRow(cells: levels),
          ],
          const SizedBox(height: AppSpacing.sm),
          ScoreBar(score: item.score),
          const SizedBox(height: AppSpacing.xxs),
          Text(track, style: text.bodySmall!.copyWith(color: c.fg2)),
          if (reasons.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.xs),
            _Reasons(reasons: reasons),
          ],
          if (!compact) ...[
            const SizedBox(height: AppSpacing.sm),
            Divider(height: AppSizes.hairline, thickness: AppSizes.hairline, color: c.hairline),
            const SizedBox(height: AppSpacing.sm),
            if (_ai) _AiSize(item: item) else _SignalSize(item: item),
          ],
        ],
      ),
    );
  }
}

/// الدرجة كشريط بسيط + الرقم من 100 (ترتيب استرشادي، مش احتمال)
class ScoreBar extends StatelessWidget {
  const ScoreBar({super.key, required this.score});

  final double score;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final value = scoreOutOf100(score);
    final digits = UnitText(l10n).number(value.toDouble(), decimals: 0);
    return Semantics(
      label: l10n.recoScoreSpoken(stripBidiIsolates(digits)),
      excludeSemantics: true,
      child: Row(
        children: [
          Text(l10n.recoScore, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
          const SizedBox(width: AppSpacing.xs),
          Expanded(
            child: LinearProgressIndicator(
              value: value / 100,
              color: c.accent,
              backgroundColor: c.inset,
              borderRadius: AppRadii.pillAll,
            ),
          ),
          const SizedBox(width: AppSpacing.xs),
          Text('$value', style: context.type.numSmall.copyWith(color: c.fg), textDirection: TextDirection.ltr),
        ],
      ),
    );
  }
}

class _Reasons extends StatelessWidget {
  const _Reasons({required this.reasons});

  final List<String> reasons;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(header: true, child: Text(l10n.recoReasonsTitle, style: text.labelSmall!.copyWith(color: c.fg3))),
        for (final r in reasons)
          Padding(
            padding: const EdgeInsets.only(top: AppSpacing.xxs),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                ExcludeSemantics(child: Text('•', style: text.bodySmall!.copyWith(color: c.fg3))),
                const SizedBox(width: AppSpacing.xs),
                Expanded(child: Text(r, style: text.bodySmall!.copyWith(color: c.fg2))),
              ],
            ),
          ),
      ],
    );
  }
}

/// اللوتات + المخاطرة (نفس بلاطات خطة الإشارة)
List<StatTileData> _sizeTiles(AppLocalizations l10n, {double? lots, double? risk, String? currency, double? riskPct}) {
  final units = UnitText(l10n);
  final code = currency ?? 'USD';
  return [
    if (lots != null)
      StatTileData(icon: Icons.scale_outlined, value: units.lotsValue(lots), label: l10n.ssLots, spoken: stripBidiIsolates(units.lots(lots))),
    if (risk != null)
      StatTileData(
        icon: Icons.shield_outlined,
        value: units.moneyCode(risk, code),
        label: riskPct == null ? l10n.ssRisk : l10n.ssRiskPct(units.percent(riskPct)),
        spoken: stripBidiIsolates([l10n.ssRisk, units.money(risk, code), if (riskPct != null) units.percent(riskPct)].join(' ')),
      ),
  ];
}

class _SignalSize extends StatelessWidget {
  const _SignalSize({required this.item});

  final Recommendation item;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final plan = item.signalPlan;
    if (plan == null) {
      return Text(l10n.recoNoPlanStored, style: context.textTheme.bodySmall!.copyWith(color: context.colors.fg2));
    }
    final tiles = _sizeTiles(
      l10n,
      lots: plan.lotsFeasible == false ? null : plan.lots,
      risk: plan.riskAmount,
      currency: plan.currency,
      riskPct: plan.riskPct,
    );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (tiles.isNotEmpty) StatTiles(tiles: tiles),
        if (plan.invalidReason case final reason?) ...[
          const SizedBox(height: AppSpacing.xs),
          AiNoteLine(icon: Icons.info_outline_rounded, text: planInvalidText(l10n, reason), iconColor: context.colors.danger),
        ],
      ],
    );
  }
}

/// حجم الـ AI setup: المخزّن، أو "احسب الحجم" (`GET /ai/setups/{id}/size`) عند الطلب
class _AiSize extends ConsumerStatefulWidget {
  const _AiSize({required this.item});

  final Recommendation item;

  @override
  ConsumerState<_AiSize> createState() => _AiSizeState();
}

class _AiSizeState extends ConsumerState<_AiSize> {
  bool _requested = false;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final small = context.textTheme.bodySmall!.copyWith(color: c.fg2);
    final setupId = widget.item.targetId;

    if (widget.item.aiSize case final size?) {
      return StatTiles(tiles: _sizeTiles(l10n, lots: size.feasible == false ? null : size.lots, risk: size.riskAmount, currency: size.currency));
    }

    Widget prompt({bool loading = false}) => Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(l10n.recoNotSized, style: small),
            AppButton.ghost(
              key: ValueKey('reco-size-$setupId'),
              label: l10n.recoSizeNow,
              icon: Icons.calculate_outlined,
              compact: true,
              loading: loading,
              onPressed: () => setState(() => _requested = true),
            ),
          ],
        );

    if (!_requested) return prompt();
    return ref.watch(aiSetupSizeProvider(setupId)).when(
          loading: () => prompt(loading: true),
          error: (_, __) => Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Semantics(liveRegion: true, child: Text(l10n.recoSizeFailed, style: small)),
              AppButton.ghost(label: l10n.tryAgain, compact: true, onPressed: () => ref.invalidate(aiSetupSizeProvider(setupId))),
            ],
          ),
          data: (result) => switch (result) {
            AiSizeReady(:final size) => StatTiles(
                tiles: _sizeTiles(
                  l10n,
                  lots: size.feasible ? size.lots : null,
                  risk: size.riskAmount,
                  currency: size.currency,
                  riskPct: size.riskPerTradePct,
                ),
              ),
            AiSizeUnavailable(needsRiskProfile: true) => Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Semantics(liveRegion: true, child: Text(l10n.recoSizeNeedsLimits, style: small)),
                  AppButton.ghost(label: l10n.recoSetLimits, compact: true, onPressed: context.pushRiskLimits),
                ],
              ),
            AiSizeUnavailable() => Semantics(liveRegion: true, child: Text(l10n.recoSizeFailed, style: small)),
          },
        );
  }
}
