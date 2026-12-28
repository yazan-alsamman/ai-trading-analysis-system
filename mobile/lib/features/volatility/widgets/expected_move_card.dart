import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../models/volatility_models.dart';
import '../view_models/volatility_view_models.dart';
import 'volatility_parts.dart';

/// MOBILE-VOLATILITY: كرت صغير بالـ Home تحت رسم الذهب مباشرة (نفس بنية كرت
/// التقويم: أيقونة، عنوان، محتوى، سهم). جاهز = شارة المستوى + "≈ X دولار اليوم"
/// + شريط p20 – p80؛ pending = سطر هادي حسب السبب؛ خطأ = سطر قصير (الشاشة بتعرض
/// التفاصيل وحاول مجددًا). الذهب مش معروض = ما في كرت.
class ExpectedMoveCard extends ConsumerWidget {
  const ExpectedMoveCard({super.key, this.topSpacing = AppSpacing.sm});

  final double topSpacing;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final today = ref.watch(volatilityTodayProvider);
    if (today.hasValue && today.value == null) return const SizedBox.shrink();

    final small = context.textTheme.bodySmall!;
    final List<Widget> content;
    final String spoken;
    LocalizedLabel? level;

    final value = today.valueOrNull;
    if (value is VolatilityReady) {
      final day = value.value;
      level = day.levelLabel;
      final headline = volHeadlineParts(context, day);
      final band = volBandText(context, day.rangeUsd);
      final usd = day.rangeUsd;
      content = [
        if (headline != null) ...[
          const SizedBox(height: AppSpacing.xxs),
          VolPhraseText(headline, numberStyle: context.type.numLarge, textStyle: context.textTheme.titleSmall!),
        ],
        if (usd != null && usd.hasBand) ...[
          const SizedBox(height: AppSpacing.xs),
          MoveBandBar(range: usd),
          const SizedBox(height: AppSpacing.xxs),
        ],
        if (band != null) Text(band, style: small.copyWith(color: c.fg2)),
      ];
      final levelText = volLevelText(context, level);
      final bandSpoken = volBandSpoken(context, usd);
      spoken = [
        if (levelText != null) l10n.volLevelSpoken(levelText),
        if (headline != null) headline.text,
        if (bandSpoken != null) bandSpoken,
      ].join('. ');
    } else if (value is VolatilityPending) {
      final line = volPendingText(context, value);
      content = [Text(line, style: small)];
      spoken = line;
    } else if (today.hasError && !today.isLoading) {
      final line = volHomeFailureText(l10n, today.error!);
      content = [Text(line, style: small)];
      spoken = line;
    } else {
      content = [
        const SizedBox(height: AppSpacing.xxs),
        const LoadingRegion(child: Skeleton(height: AppSpacing.md, radius: AppRadii.badge)),
      ];
      spoken = '';
    }

    return Padding(
      padding: EdgeInsets.only(top: topSpacing),
      child: AppCard(
        onTap: context.pushVolatility,
        semanticLabel: stripBidiIsolates([l10n.volTitle, if (spoken.isNotEmpty) spoken].join('. ')),
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
        child: ExcludeSemantics(
          child: Row(
            children: [
              Icon(Icons.speed_outlined, size: AppSizes.iconMd, color: c.accent),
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
                        Text(l10n.volTitle, style: context.textTheme.titleSmall),
                        if (level != null) VolLevelChip(level),
                      ],
                    ),
                    ...content,
                  ],
                ),
              ),
              Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3),
            ],
          ),
        ),
      ),
    );
  }
}
