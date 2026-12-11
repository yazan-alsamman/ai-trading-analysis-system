import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/router/app_navigator.dart';
import '../../../core/data/clock.dart';
import '../../../core/data/network_status.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/direction_badge.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/headings.dart';
import '../../../l10n/app_localizations.dart';
import '../models/ai_setup.dart';
import '../view_models/ai_setups_view_model.dart';
import 'ai_setup_widgets.dart';

/// R7a: "AI setups · XAU/USD · 15m" فوق تبويب Signals، لكل أداة حقيقية (الذهب
/// اليوم): زر المتابعة، الـ setup الحالي (أو الحالة الفاضية)، و"Past setups".
/// فلاتر الـ Strategy ما بتطبّق هون. `aiSetups` مطفي أو ولا أداة حقيقية = ولا شي.
class AiSetupsSection extends ConsumerWidget {
  const AiSetupsSection({super.key});

  /// السحب للتحديث بتبويب Signals
  static Future<void> refresh(WidgetRef ref) async {
    final symbols = ref.read(aiSetupSymbolsProvider);
    if (symbols.isEmpty) return;
    await Future.wait([
      ref.read(aiSetupsStoreProvider.notifier).refresh().catchError((Object _) {}),
      for (final s in symbols) ...[
        if (ref.exists(aiSetupHistoryViewModelProvider(s)))
          ref.read(aiSetupHistoryViewModelProvider(s).notifier).refresh().catchError((Object _) {}),
      ],
    ]);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final symbols = ref.watch(aiSetupSymbolsProvider);
    if (symbols.isEmpty) return const SizedBox.shrink();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final symbol in symbols) ...[
          _InstrumentSetups(key: ValueKey('ai-setups-$symbol'), symbol: symbol),
          const SizedBox(height: AppSpacing.lg),
        ],
      ],
    );
  }
}

class _InstrumentSetups extends ConsumerWidget {
  const _InstrumentSetups({super.key, required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    // الاشتراك الحي طول ما هالقسم ظاهر
    ref.watch(aiSetupsLiveProvider(symbol));
    final store = ref.watch(aiSetupsStoreProvider);
    final current = ref.watch(currentAiSetupProvider(symbol));
    final following = ref.watch(aiFollowViewModelProvider(symbol)).valueOrNull ?? false;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(
          header: true,
          child: Row(
            children: [
              ExcludeSemantics(child: Icon(Icons.auto_awesome_outlined, size: AppSizes.iconMd, color: c.forecast)),
              const SizedBox(width: AppSpacing.xs),
              Expanded(child: Text(l10n.aiSetupsTitle(symbol, '15m'), style: context.textTheme.titleMedium)),
            ],
          ),
        ),
        const SizedBox(height: AppSpacing.xs),
        _FollowCard(symbol: symbol),
        const SizedBox(height: AppSpacing.sm),
        if (current != null)
          AiSetupCard(
            setup: current,
            symbol: symbol,
            title: l10n.aiSetupsCurrentTitle,
            onTap: () => context.pushAiSetup(current.setupId),
          )
        else if (store.hasError && !store.hasValue)
          _InlineError(
            message: l10n.aiSetupsLoadError,
            onRetry: () => ref.invalidate(aiSetupsStoreProvider),
          )
        else if (following && store.hasValue)
          _Note(icon: Icons.radar_rounded, text: l10n.aiSetupsEmpty(aiInstrumentName(l10n, symbol))),
        const SizedBox(height: AppSpacing.md),
        _PastSetups(symbol: symbol),
      ],
    );
  }
}

/// "Notify me of new gold setups" + سطر الشرح (متفائل، بيرجع لو فشل)
class _FollowCard extends ConsumerWidget {
  const _FollowCard({required this.symbol});

  final String symbol;

  Future<void> _toggle(BuildContext context, WidgetRef ref, bool on) async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    try {
      await ref.read(aiFollowViewModelProvider(symbol).notifier).setFollowing(on);
    } on AiSetupsOfflineException {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.aiFollowOffline)));
    } on Object {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.aiFollowFailed)));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final follow = ref.watch(aiFollowViewModelProvider(symbol));
    final offline = ref.watch(networkStatusProvider) == NetworkStatus.offline;
    final following = follow.valueOrNull ?? false;
    final title = symbol == 'XAU/USD' ? l10n.aiFollowGold : l10n.aiFollowSymbol(symbol);
    final String? subtitle = offline
        ? l10n.aiFollowOffline
        : follow.hasError && !follow.hasValue
            ? l10n.aiFollowError
            : !following && follow.hasValue
                ? l10n.aiFollowHint
                : null;

    return AppCard(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.xxs),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            value: following,
            onChanged: offline || !follow.hasValue ? null : (on) => _toggle(context, ref, on),
            title: Text(title, style: context.textTheme.bodyLarge),
            subtitle: subtitle == null ? null : Text(subtitle, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
            secondary: ExcludeSemantics(
              child: Icon(
                following ? Icons.notifications_active_outlined : Icons.notifications_none_rounded,
                color: following ? c.accent : c.fg2,
              ),
            ),
          ),
          if (follow.hasError && !follow.hasValue && !offline)
            Align(
              alignment: AlignmentDirectional.centerStart,
              child: AppButton.ghost(
                label: l10n.tryAgain,
                compact: true,
                onPressed: () => ref.invalidate(aiFollowViewModelProvider(symbol)),
              ),
            ),
        ],
      ),
    );
  }
}

/// "Past setups": ملخّص المحمّل بس + "Small sample" + الصفوف + "Show more"
class _PastSetups extends ConsumerWidget {
  const _PastSetups({required this.symbol});

  final String symbol;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final history = ref.watch(aiSetupHistoryViewModelProvider(symbol));
    final now = ref.watch(clockProvider).valueOrNull ?? DateTime.now();

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(header: true, child: Eyebrow(l10n.aiPastTitle)),
        const SizedBox(height: AppSpacing.xs),
        history.when(
          skipLoadingOnRefresh: true,
          loading: () => LoadingRegion(
            child: Column(
              children: [
                for (var i = 0; i < 3; i++) ...[
                  if (i > 0) const SizedBox(height: AppSpacing.xs),
                  const Skeleton(height: AppSpacing.xxl),
                ],
              ],
            ),
          ),
          error: (_, __) => _InlineError(
            message: l10n.aiPastError,
            onRetry: () => ref.invalidate(aiSetupHistoryViewModelProvider(symbol)),
          ),
          data: (state) {
            if (state.items.isEmpty) return _Note(icon: Icons.history_rounded, text: l10n.aiPastEmpty);
            final summary = state.summary;
            final parts = [
              summary.total == 1 ? l10n.aiSummarySetupOne : l10n.aiSummarySetups('${summary.total}'),
              l10n.aiSummaryTarget('${summary.targetHits}'),
              l10n.aiSummaryStop('${summary.stopHits}'),
              if (summary.expired > 0) l10n.aiSummaryExpired('${summary.expired}'),
            ];
            return Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Semantics(
                  container: true,
                  label: [parts.join(', '), l10n.aiPastNote, if (summary.isSmallSample) l10n.aiSmallSample].join('. '),
                  excludeSemantics: true,
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Wrap(
                        spacing: AppSpacing.xs,
                        runSpacing: AppSpacing.xxs,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          Text(parts.join(' · '), style: context.textTheme.bodyMedium),
                          if (summary.isSmallSample)
                            AiTagBadge(
                              icon: Icons.info_outline_rounded,
                              label: l10n.aiSmallSample,
                              fg: c.warning,
                              bg: c.warningSoft,
                            ),
                        ],
                      ),
                      const SizedBox(height: AppSpacing.xxs),
                      Text(l10n.aiPastNote, style: context.textTheme.labelSmall!.copyWith(color: c.fg3)),
                    ],
                  ),
                ),
                const SizedBox(height: AppSpacing.sm),
                Material(
                  color: c.card,
                  shape: RoundedRectangleBorder(borderRadius: AppRadii.card, side: BorderSide(color: c.hairline)),
                  clipBehavior: Clip.antiAlias,
                  child: Column(
                    children: [
                      for (final (i, setup) in state.items.indexed) ...[
                        if (i > 0) Divider(height: 1, thickness: 1, color: c.hairline, indent: AppSpacing.md),
                        AiHistoryRow(
                          key: ValueKey(setup.setupId),
                          setup: setup,
                          now: now,
                          onTap: () => context.pushAiSetup(setup.setupId),
                        ),
                      ],
                    ],
                  ),
                ),
                if (state.loadMoreFailed) ...[
                  const SizedBox(height: AppSpacing.xs),
                  Text(l10n.aiPastMoreError, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
                ],
                if (state.hasMore)
                  Align(
                    alignment: AlignmentDirectional.centerStart,
                    child: state.loadingMore
                        ? const Padding(
                            padding: EdgeInsets.all(AppSpacing.sm),
                            child: SizedBox.square(dimension: 24, child: CircularProgressIndicator(strokeWidth: 2)),
                          )
                        : AppButton.ghost(
                            label: state.loadMoreFailed ? l10n.tryAgain : l10n.aiPastMore,
                            trailingIcon: Icons.expand_more_rounded,
                            compact: true,
                            onPressed: () => ref.read(aiSetupHistoryViewModelProvider(symbol).notifier).loadMore(),
                          ),
                  ),
              ],
            );
          },
        ),
      ],
    );
  }
}

/// صف setup سابق: التاريخ، الاتجاه، النتيجة، R بالإشارة. عقدة صوتية وحدة.
class AiHistoryRow extends StatelessWidget {
  const AiHistoryRow({super.key, required this.setup, required this.now, required this.onTap});

  final AiSetup setup;
  final DateTime now;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final when = setup.generatedAt == null ? null : aiTime(context, setup.generatedAt!, now: now);
    final outcome = setup.outcome;
    final r = setup.realizedR;
    final label = [
      if (when != null) when,
      setup.direction.label(l10n),
      if (outcome != null) aiOutcomeLabel(l10n, outcome, setup.outcomeRaw),
      if (r != null) aiSignedRLabel(l10n, r),
    ].join(', ');

    return Semantics(
      container: true,
      button: true,
      label: label,
      hint: l10n.aiSetupOpenHint,
      onTap: onTap,
      excludeSemantics: true,
      child: InkWell(
        onTap: onTap,
        child: ConstrainedBox(
          constraints: const BoxConstraints(minHeight: AppSizes.minTap + AppSpacing.xs),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      if (when != null)
                        Text(when, style: context.textTheme.labelMedium!.copyWith(color: c.fg2)),
                      const SizedBox(height: AppSpacing.xxs),
                      Wrap(
                        spacing: AppSpacing.xs,
                        runSpacing: AppSpacing.xxs,
                        crossAxisAlignment: WrapCrossAlignment.center,
                        children: [
                          DirectionBadge(setup.direction),
                          if (outcome != null) AiOutcomeBadge(outcome: outcome, raw: setup.outcomeRaw),
                          // جوّا الـ Wrap (مش آخر الصف) حتى الخط الكبير ما يضغط الشارات
                          if (r != null) AiSignedRText(r),
                        ],
                      ),
                    ],
                  ),
                ),
                const SizedBox(width: AppSpacing.xxs),
                Icon(Icons.chevron_right_rounded, size: AppSizes.iconMd, color: c.fg3),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _Note extends StatelessWidget {
  const _Note({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return AppCard(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(child: Icon(icon, size: AppSizes.iconMd, color: c.fg2)),
          const SizedBox(width: AppSpacing.sm),
          Expanded(child: Text(text, style: context.textTheme.bodyMedium)),
        ],
      ),
    );
  }
}

class _InlineError extends StatelessWidget {
  const _InlineError({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(message, style: context.textTheme.bodyMedium),
          AppButton.ghost(label: l10n.tryAgain, compact: true, onPressed: onRetry),
        ],
      ),
    );
  }
}
