import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/western_digits.dart';
import '../../../core/format/formatters.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/direction_badge.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/models/instrument_catalog.dart';
import '../models/expert.dart';
import '../models/expert_signal.dart';
import '../view_models/expert_signals_view_model.dart';

// ═══════════════════════════════════════════════════════════
// تبويب "Signals" بملف الخبير (R6c، D7 3) - "The expert's own signals"
// ═══════════════════════════════════════════════════════════
//
// إشارات استراتيجيات الخبير نفسه (`GET /experts/{id}/signals`). ولا مرة بتنخلط مع
// قائمة إشارات نموذج الـ AI (تبويب Signals) أو مزوّديها: مكتوب فوق إنها من الخبير.
// الوصول من `entitlements.signals_feed` تبع `GET /experts/{id}` (المشترك بالميزة،
// الخبير نفسه، الأدمن)؛ غيرهم (أو 403) = حالة مقفولة + "See plans". القوة كلمة +
// شريط بس، ولا مرة احتمال أو نسبة. ما في كاش offline.

/// السعر بدقة الأداة من الكتالوج، وإلا لحد 5 منازل بلا أصفار زايدة
String expertSignalPrice(String symbol, double value) {
  final precision = catalogInstrument(symbol)?.precision;
  return precision == null ? Formatters.trimZeros(value.toStringAsFixed(5)) : Formatters.number(value, precision);
}

String strengthWord(AppLocalizations l10n, ExpertSignalStrength strength) => switch (strength) {
      ExpertSignalStrength.weak => l10n.strengthWeak,
      ExpertSignalStrength.moderate => l10n.strengthModerate,
      ExpertSignalStrength.strong => l10n.strengthStrong,
    };

class ExpertSignalsTab extends ConsumerWidget {
  const ExpertSignalsTab({super.key, required this.expert, required this.onSeePlans});

  final Expert expert;

  /// "See plans": رجوع لتبويب الملف عند الخطط
  final VoidCallback onSeePlans;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final entitled = expert.entitlements['signals_feed'] ?? false;
    final header = _Header(expert: expert);

    Widget list(List<Widget> children, {Future<void> Function()? onRefresh}) {
      final view = ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
        children: [header, const SizedBox(height: AppSpacing.md), ...children],
      );
      return onRefresh == null ? view : RefreshIndicator(color: context.colors.accent, onRefresh: onRefresh, child: view);
    }

    // مش مشترك بالميزة: ولا طلب
    if (!entitled) return list([_Locked(expert: expert, onSeePlans: onSeePlans)]);

    final provider = expertSignalsViewModelProvider(expert.id);
    final signals = ref.watch(provider);
    Future<void> refresh() async {
      ref.invalidate(provider);
      try {
        await ref.read(provider.future);
      } catch (_) {}
    }

    return signals.when(
      skipLoadingOnRefresh: true,
      loading: () => list([
        const LoadingRegion(
          child: Column(children: [
            Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
            SizedBox(height: AppSpacing.sm),
            Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
          ]),
        ),
      ]),
      error: (error, _) => list(
        [
          if (error is ApiException && error.isOffline)
            EmptyState(
              icon: Icons.cloud_off_outlined,
              title: l10n.offlineBannerTitle,
              message: l10n.expertSignalsOffline,
              actionLabel: l10n.tryAgain,
              onAction: () => ref.invalidate(provider),
            )
          else
            ErrorState(message: l10n.expertSignalsError, onRetry: () => ref.invalidate(provider)),
        ],
        onRefresh: refresh,
      ),
      data: (state) {
        if (state.locked) return list([_Locked(expert: expert, onSeePlans: onSeePlans)]);
        if (state.items.isEmpty) {
          return list(
            [
              EmptyState(
                icon: Icons.insights_outlined,
                title: l10n.expertSignalsEmptyTitle,
                message: l10n.expertSignalsEmptyBody(expert.name),
              ),
            ],
            onRefresh: refresh,
          );
        }
        final footer = state.hasMore || state.moreFailed;
        // lazy: الصفوف بتنبنى لما تقرب، والصفحة الجاية لما يبيّن آخر سطر
        return RefreshIndicator(
          color: context.colors.accent,
          onRefresh: refresh,
          child: ListView.builder(
            physics: const AlwaysScrollableScrollPhysics(),
            padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
            itemCount: state.items.length + 1 + (footer ? 1 : 0),
            itemBuilder: (context, i) {
              if (i == 0) return Padding(padding: const EdgeInsets.only(bottom: AppSpacing.md), child: header);
              final index = i - 1;
              if (index == state.items.length) {
                return _MoreRow(
                  state: state,
                  onLoad: ref.read(provider.notifier).loadMore,
                  onRetry: ref.read(provider.notifier).retryMore,
                );
              }
              return Padding(
                padding: const EdgeInsets.only(bottom: AppSpacing.sm),
                child: ExpertSignalRow(signal: state.items[index]),
              );
            },
          ),
        );
      },
    );
  }
}

/// "The expert's own signals" + "Made by <name>, not by the AI model."
class _Header extends StatelessWidget {
  const _Header({required this.expert});

  final Expert expert;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        ExcludeSemantics(child: Icon(Icons.person_outline_rounded, size: AppSizes.iconMd, color: c.fg2)),
        const SizedBox(width: AppSpacing.xs),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Semantics(header: true, child: Text(l10n.expertSignalsTitle, style: context.textTheme.titleMedium)),
              const SizedBox(height: AppSpacing.xxs),
              Text(l10n.expertSignalsSubtitle(expert.name), style: context.textTheme.bodySmall),
            ],
          ),
        ),
      ],
    );
  }
}

/// مقفول: "Signals are for subscribers of <plans>" + "See plans" (أو إنو ما في خطة فيها إشارات)
class _Locked extends StatelessWidget {
  const _Locked({required this.expert, required this.onSeePlans});

  final Expert expert;
  final VoidCallback onSeePlans;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final plans = expert.plansWith('signals_feed');
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(Icons.lock_outline_rounded, size: AppSizes.iconMd, color: c.fg2),
              const SizedBox(width: AppSpacing.xs),
              Expanded(
                child: Text(
                  plans.isEmpty
                      ? l10n.expertSignalsNoPlan(expert.name)
                      : l10n.expertSignalsLocked(plans.map((p) => p.name).join(', ')),
                  style: context.textTheme.bodyLarge!.copyWith(color: c.fg),
                ),
              ),
            ],
          ),
          if (plans.isNotEmpty) ...[
            const SizedBox(height: AppSpacing.md),
            AppButton.secondary(label: l10n.expertSignalsSeePlans, expand: true, onPressed: onSeePlans),
          ],
        ],
      ),
    );
  }
}

/// آخر القائمة: الصفحة الجاية (مرة وحدة لما يبيّن)، أو "Try again" بعد فشل
class _MoreRow extends StatelessWidget {
  const _MoreRow({required this.state, required this.onLoad, required this.onRetry});

  final ExpertSignalsState state;
  final Future<void> Function() onLoad;
  final Future<void> Function() onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    if (state.moreFailed) {
      return Column(
        children: [
          Text(l10n.expertSignalsMoreError, style: context.textTheme.bodySmall, textAlign: TextAlign.center),
          AppButton.ghost(label: l10n.tryAgain, icon: Icons.refresh_rounded, compact: true, onPressed: onRetry),
        ],
      );
    }
    if (!state.loadingMore) WidgetsBinding.instance.addPostFrameCallback((_) => onLoad());
    return const SizedBox(
      height: AppSizes.minTap,
      child: Center(child: SizedBox.square(dimension: 20, child: CircularProgressIndicator(strokeWidth: 2))),
    );
  }
}

/// إشارة من الخبير: الأداة، Long / Short (سهم + كلمة)، السعر، الوقت (توقيت الجهاز)،
/// القوة (كلمة + شريط، مش احتمال)، السبب كما هو، والخطة لما موجودة. عقدة وحدة.
class ExpertSignalRow extends StatelessWidget {
  const ExpertSignalRow({super.key, required this.signal});

  final ExpertSignal signal;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final text = context.textTheme;
    final s = signal;
    final local = s.time.toLocal();
    final time = westernDigits('${MaterialLocalizations.of(context).formatShortDate(local)} ${Formatters.clock(local)}');
    final name = l10n.instrumentName(s.symbol);
    final price = expertSignalPrice(s.symbol, s.price);
    final plan = s.plan;
    final planLines = <(String, String)>[
      if (plan?.entry case final v?) (l10n.expertSignalEntry, expertSignalPrice(s.symbol, v)),
      if (plan?.stop case final v?) (l10n.expertSignalStop, expertSignalPrice(s.symbol, v)),
      for (final (i, t) in (plan?.targets ?? const <ExpertSignalTarget>[]).indexed)
        (
          l10n.expertSignalTarget(i + 1),
          [
            expertSignalPrice(s.symbol, t.price),
            if (t.r case final r?) '${Formatters.trimZeros(r.toStringAsFixed(2))} R',
            if (t.closePct case final p?) l10n.expertSignalClose(Formatters.trimZeros(p.toStringAsFixed(1))),
          ].join(' · '),
        ),
      if (plan?.riskPct case final p?)
        (l10n.expertSignalRisk, l10n.expertSignalRiskPct(Formatters.trimZeros(p.toStringAsFixed(2))))
      else if (plan?.riskAmount case final a?)
        (l10n.expertSignalRisk, Formatters.grouped(a, decimals: 2)),
    ];
    final strength = s.strength;
    final label = [
      name == s.symbol ? s.symbol : '$name, ${s.symbol}',
      s.direction.label(l10n),
      l10n.expertSignalPrice(price),
      time,
      if (strength != null) l10n.signalStrengthLabel(strengthWord(l10n, strength)),
      if (s.reason.isNotEmpty) s.reason,
      for (final (k, v) in planLines) '$k: $v',
    ].join('. ');

    return Semantics(
      container: true,
      label: label,
      excludeSemantics: true,
      child: AppCard(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Wrap(
              spacing: AppSpacing.xs,
              runSpacing: AppSpacing.xxs,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(name, style: text.titleSmall!.copyWith(color: c.fg)),
                if (name != s.symbol) Text(s.symbol, style: text.bodySmall),
                DirectionBadge(s.direction),
                if (s.timeframe case final tf? when tf.isNotEmpty) Text(tf, style: text.labelMedium!.copyWith(color: c.fg2)),
              ],
            ),
            const SizedBox(height: AppSpacing.xs),
            Wrap(
              spacing: AppSpacing.md,
              runSpacing: AppSpacing.xxs,
              children: [
                Text(l10n.expertSignalPrice(price), style: text.bodyLarge!.copyWith(color: c.fg)),
                Text(time, style: text.bodySmall),
              ],
            ),
            if (strength != null) ...[
              const SizedBox(height: AppSpacing.xs),
              _StrengthLine(strength: strength),
            ],
            if (s.reason.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.xs),
              Text(s.reason, style: text.bodyMedium!.copyWith(color: c.fg2)),
            ],
            if (planLines.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.sm),
              DecoratedBox(
                decoration: BoxDecoration(color: c.inset, borderRadius: AppRadii.card),
                child: Padding(
                  padding: const EdgeInsets.all(AppSpacing.sm),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      for (final (k, v) in planLines)
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: AppSpacing.xxs / 2),
                          child: Wrap(
                            spacing: AppSpacing.xs,
                            children: [
                              Text(k, style: text.bodySmall),
                              Text(v, style: text.bodyMedium!.copyWith(color: c.fg)),
                            ],
                          ),
                        ),
                    ],
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// "Strength" + 3 قطع (1 ضعيفة، 2 متوسطة، 3 قوية) + الكلمة. ولا رقم ولا %.
class _StrengthLine extends StatelessWidget {
  const _StrengthLine({required this.strength});

  final ExpertSignalStrength strength;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final filled = strength.index + 1;
    return Wrap(
      spacing: AppSpacing.xs,
      crossAxisAlignment: WrapCrossAlignment.center,
      children: [
        Text(l10n.signalStrength, style: context.textTheme.bodySmall),
        Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (var i = 0; i < 3; i++) ...[
              if (i > 0) const SizedBox(width: 2),
              Container(
                width: 14,
                height: 6,
                decoration: BoxDecoration(
                  color: i < filled ? c.fg2 : c.hairline,
                  borderRadius: BorderRadius.circular(3),
                ),
              ),
            ],
          ],
        ),
        Text(strengthWord(l10n, strength), style: context.textTheme.labelMedium!.copyWith(color: c.fg)),
      ],
    );
  }
}
