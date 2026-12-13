import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/data/instrument_resolver.dart';
import '../view_models/strategy_lab_providers.dart';
import 'strategy_lab_text.dart';
import 'strategy_lab_widgets.dart';

/// R7c: قسم "Strategy lab" بتبويب Signals (تحت "AI performance" مباشرة): كرت
/// واحد محايد (مش ستايل الـ AI البنفسجي) + "Rule-based · not AI": الاستراتيجية
/// المختارة، إشارتها الحالية من الخادم، ملخّص آخر اختبار (لحد 3 أرقام) إذا في،
/// و"Open strategy lab". الذهب مش محلول / الكتالوج لسا = ولا شي (ولا فراغ).
/// R7c2: الـ preview فشل / مش متاح = الكرت فيه بس "Open strategy lab".
/// R7c3: وبلا اتصال كمان (فورًا)؛ رجوع الاتصال / التطبيق = سؤال واحد والكرت بيرجع.
class StrategyLabSection extends ConsumerWidget {
  const StrategyLabSection({super.key});

  /// السحب للتحديث بالتبويب
  static void refresh(WidgetRef ref) {
    // R7c3: بلا اتصال = ولا طلب؛ رجوع الاتصال بيحدّث لحالو
    if (!ref.read(labConnectionProvider).online) return;
    ref.invalidate(strategySignalProvider);
    ref.invalidate(pastBacktestsProvider);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final symbol = ref.watch(goldSymbolProvider);
    final selected = ref.watch(selectedStrategyProvider).valueOrNull;
    if (symbol == null || selected == null) return const SizedBox.shrink();
    final name = strategyDisplayName(l10n, selected.strategy, selected.values);
    // R7c3: بلا اتصال = نفس الفشل فورًا (بس "Open strategy lab"، ولا إشارة قديمة)
    final offline = ref.watch(labConnectionProvider.select((c) => !c.online));
    final signalFailed =
        offline || ref.watch(strategySignalProvider(selected.signalQuery).select((s) => s.hasError && !s.isLoading));
    final last = ref.watch(lastCompletedBacktestProvider(selected.strategy.key));
    final tiles = last?.metrics == null || signalFailed
        ? const <StatTileData>[]
        : backtestStatTiles(context, last!.metrics!, max: 3, currency: last.moneyCurrency);
    final open = Align(
      alignment: AlignmentDirectional.centerStart,
      child: AppButton.secondary(
        label: l10n.labOpen,
        trailingIcon: Icons.chevron_right_rounded,
        compact: true,
        onPressed: context.pushStrategyLab,
      ),
    );

    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.lg),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          LabSectionTitle(l10n.labTitle),
          AppCard(
            child: signalFailed
                ? open
                : Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Wrap(
                        spacing: AppSpacing.xs,
                        runSpacing: AppSpacing.xxs,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          Text(name, style: context.textTheme.titleSmall),
                          const RuleBasedTag(),
                        ],
                      ),
                      Text('${selected.timeframe.label} · ${l10n.goldName}', style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
                      const SizedBox(height: AppSpacing.sm),
                      StrategySignalSummary(query: selected.signalQuery, symbol: symbol, title: name),
                      if (tiles.isNotEmpty) ...[
                        const SizedBox(height: AppSpacing.sm),
                        Text(l10n.labLastBacktest, style: context.textTheme.labelSmall!.copyWith(color: c.fg3)),
                        const SizedBox(height: AppSpacing.xxs),
                        StatTiles(tiles: tiles, perRow: 3),
                      ],
                      const SizedBox(height: AppSpacing.xs),
                      open,
                    ],
                  ),
          ),
        ],
      ),
    );
  }
}
