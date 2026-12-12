import 'package:flutter/material.dart';

import '../../../core/format/formatters.dart';
import '../../../core/theme/theme_context.dart';
import '../../../l10n/app_localizations.dart';
import '../data/market_status.dart';

/// R7a3: "Monday" + "01:00" of [opensAt] in the DEVICE time zone, app language.
(String day, String time) marketOpensParts(AppLocalizations l10n, DateTime opensAt) {
  final local = opensAt.toLocal();
  return (l10n.weekdayName(local.weekday), Formatters.clock(local));
}

/// R7a3: the one pill of a REAL instrument's market status (Market screen,
/// Signals header, Home row): icon + word, never colour alone. Live = accent
/// dot; Delayed / Market closed = neutral. Closed with a known open time →
/// a second line "Opens Monday 01:00" ([showOpens]); the spoken label always
/// carries it ("Market closed, opens Monday 01:00").
class MarketStatusPill extends StatelessWidget {
  const MarketStatusPill({
    super.key,
    required this.status,
    this.showOpens = true,
    this.realSource = false,
    this.crossAxisAlignment = CrossAxisAlignment.start,
  });

  final MarketStatus status;
  final bool showOpens;

  /// Market screen: the spoken label also says the source (U1)
  final bool realSource;
  final CrossAxisAlignment crossAxisAlignment;

  static const double _dot = 6;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final (String word, Color color, IconData? icon) = switch (status.kind) {
      MarketStatusKind.live => (l10n.feedLive, c.accent, null),
      MarketStatusKind.delayed => (l10n.feedDelayed, c.fg3, Icons.schedule_rounded),
      MarketStatusKind.closed => (l10n.feedMarketClosed, c.fg3, Icons.lock_clock_outlined),
    };
    final opensAt = status.isClosed ? status.opensAt : null;
    final opens = opensAt == null ? null : marketOpensParts(l10n, opensAt);
    final label = [
      word,
      if (opens != null) l10n.marketOpensSpoken(opens.$1, opens.$2),
      if (realSource) l10n.feedSourceReal,
    ].join(', ');
    final labelStyle = context.textTheme.labelSmall!;

    final pill = DecoratedBox(
      decoration: BoxDecoration(
        borderRadius: AppRadii.pillAll,
        border: Border.all(color: c.hairline),
      ),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs / 2),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (icon == null)
              Container(
                width: _dot,
                height: _dot,
                decoration: BoxDecoration(color: color, shape: BoxShape.circle),
              )
            else
              Icon(icon, size: AppSizes.iconSm * 0.75, color: color),
            const SizedBox(width: AppSpacing.xxs),
            // narrow places (Home row, text scale 2): the word wraps inside
            Flexible(child: Text(word, style: labelStyle.copyWith(color: c.fg2))),
          ],
        ),
      ),
    );

    return Semantics(
      container: true,
      label: label,
      excludeSemantics: true,
      child: opens == null || !showOpens
          ? pill
          : Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: crossAxisAlignment,
              children: [
                pill,
                const SizedBox(height: AppSpacing.xxs / 2),
                Text(
                  l10n.marketOpensAt(opens.$1, opens.$2),
                  style: labelStyle.copyWith(color: c.fg2),
                  textAlign: crossAxisAlignment == CrossAxisAlignment.end ? TextAlign.end : TextAlign.start,
                ),
              ],
            ),
    );
  }
}
