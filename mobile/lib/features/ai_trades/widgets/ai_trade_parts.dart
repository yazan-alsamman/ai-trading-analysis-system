import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/direction_badge.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../risk/models/risk_profile.dart';
import '../../risk/view_models/risk_profile_providers.dart';
import '../../signals/widgets/ai_setup_widgets.dart';
import '../models/ai_trade.dart';
import '../view_models/ai_trades_view_models.dart';

/// عملة الربح / الخسارة: عملة الحساب بملف المخاطرة (الخادم بيحسب `pnl` فيها)
String aiTradesCurrency(WidgetRef ref) =>
    ref.watch(riskProfileProvider).valueOrNull?.displayCurrency ?? kRiskAccountCurrency;

/// سطر صفقة بـ "AI trades I took": الاتجاه + الأداة + الحالة، وقت الأخد والحجم،
/// الخطة (Entry / Stop / Target)، وبعد ما تخلص R كبير بالإشارة + الربح / الخسارة.
/// عقدة صوتية وحدة (زر): الضغط = تفاصيل الـ setup.
class AiTradeRow extends ConsumerWidget {
  const AiTradeRow({super.key, required this.trade, required this.onTap});

  final AiTrade trade;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final u = UnitText(l10n);
    final symbol = ref.watch(aiSymbolByInstrumentIdProvider)[trade.instrumentId];
    final p = aiPrecision(ref, symbol);
    final take = trade.take;
    final closed = trade.isClosed;
    final r = closed ? take.realizedR : null;
    final pnl = closed ? take.pnl : null;
    final currency = aiTradesCurrency(ref);
    final when = l10n.aiTrTakenAt(aiDateTime(context, take.takenAt));
    final takenLine = [when, if (take.lots case final v?) u.lots(v)].join(kPhraseSeparator);
    final cells = [
      if (trade.entry case final v?) (l10n.zoneEntry, aiPrice(v, p), c.accent),
      if (trade.sl case final v?) (l10n.zoneStop, aiPrice(v, p), c.down),
      if (trade.tp case final v?) (l10n.zoneTarget, aiPrice(v, p), c.up),
    ];
    final String? note = !closed
        ? l10n.aiTrResultPending
        : r == null
            ? l10n.aiTrNoResult
            : null;
    final state = aiStateLabel(l10n, trade.state, trade.stateRaw);
    final spoken = stripBidiIsolates([
      l10n.aiTrRowSpoken,
      trade.direction.label(l10n),
      if (symbol != null) symbol,
      if (state.isNotEmpty) state,
      takenLine,
      for (final (label, value, _) in cells) '$label $value',
      if (r != null) '${l10n.aiResultR} ${aiSignedRLabel(l10n, r)}',
      if (pnl != null) '${l10n.aiTrPnl} ${u.money(pnl, currency, signed: true)}',
      if (note != null) note,
    ].join(', '));
    final large = MediaQuery.textScalerOf(context).scale(1) > StatTiles.largeTextScale;

    final head = Wrap(
      spacing: AppSpacing.xs,
      runSpacing: AppSpacing.xxs,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        DirectionBadge(trade.direction),
        if (symbol != null) Text(symbol, style: context.type.numSmall, textDirection: TextDirection.ltr),
        if (state.isNotEmpty) AiStateBadge(state: trade.state, raw: trade.stateRaw),
      ],
    );
    final result = r == null ? null : AiSignedRText(r, style: context.type.numLarge);

    return Semantics(
      container: true,
      button: true,
      label: spoken,
      hint: l10n.aiSetupOpenHint,
      onTap: onTap,
      excludeSemantics: true,
      child: AppCard(
        onTap: onTap,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (large || result == null)
              head
            else
              Row(
                children: [
                  Expanded(child: head),
                  const SizedBox(width: AppSpacing.sm),
                  result,
                ],
              ),
            if (large && result != null) ...[const SizedBox(height: AppSpacing.xs), result],
            const SizedBox(height: AppSpacing.xs),
            Text(takenLine, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
            if (cells.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.sm),
              LevelsRow(cells: cells),
            ],
            if (pnl != null) ...[
              const SizedBox(height: AppSpacing.xs),
              AiLevelLine(label: l10n.aiTrPnl, value: u.moneyCode(pnl, currency, signed: true)),
            ],
            if (note != null) ...[
              const SizedBox(height: AppSpacing.xs),
              AiNoteLine(icon: closed ? Icons.info_outline_rounded : Icons.hourglass_empty_rounded, text: note),
            ],
          ],
        ),
      ),
    );
  }
}

/// الملخّص: العدد، الرابحة، الخاسرة، مجموع R، من المحمّل بس (مكتوب تحت)
class AiTradesSummaryView extends StatelessWidget {
  const AiTradesSummaryView({super.key, required this.summary, required this.total, required this.hasMore});

  final AiTradesSummary summary;
  final int total;
  final bool hasMore;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final totalR = summary.totalR;
    final note = context.textTheme.labelSmall!.copyWith(color: c.fg3);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        StatTiles(
          perRow: 2,
          tiles: [
            StatTileData(
              icon: Icons.menu_book_outlined,
              value: '${summary.count}',
              label: l10n.aiTrStatTrades,
              spoken: l10n.aiTrSpokenTrades('${summary.count}'),
            ),
            StatTileData(
              icon: Icons.check_rounded,
              value: '${summary.wins}',
              label: l10n.aiTrStatWins,
              spoken: l10n.aiTrSpokenWins('${summary.wins}'),
            ),
            StatTileData(
              icon: Icons.close_rounded,
              value: '${summary.losses}',
              label: l10n.aiTrStatLosses,
              spoken: l10n.aiTrSpokenLosses('${summary.losses}'),
            ),
            if (totalR != null)
              StatTileData(
                icon: Icons.functions_rounded,
                value: aiSignedR(totalR),
                label: l10n.aiTrStatTotalR,
                spoken: l10n.aiTrSpokenTotalR(aiSignedRLabel(l10n, totalR)),
                valueColor: totalR > 0 ? c.up : (totalR < 0 ? c.down : null),
              ),
          ],
        ),
        const SizedBox(height: AppSpacing.xs),
        Text(
          hasMore ? l10n.aiTrSummaryLoaded(count: '${summary.count}', total: '$total') : l10n.aiTrSummaryAll,
          style: note,
        ),
        Text(l10n.aiTrSummaryClosedOnly, style: note),
        Text(l10n.aiPastNote, style: note),
      ],
    );
  }
}
