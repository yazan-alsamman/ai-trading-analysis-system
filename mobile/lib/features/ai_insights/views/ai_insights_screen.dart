import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/formatters.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/source_tag.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/models/market_models.dart';
import '../data/ai_insights_repository.dart';

/// AI insights: النطاق المعتاد لليوم، الـ rule-based setups، وإشارات TRIAD.
/// كل قسم بيتحمّل لحاله (فشل قسم ما بيخفي الباقي)، والسحب لتحت بيحدّث الكل.
class AiInsightsScreen extends ConsumerWidget {
  const AiInsightsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final simulated = ref.watch(aiInsightsRepositoryProvider).isSimulated;
    final symbol = ref.watch(typicalRangeSymbolProvider);

    Future<void> refresh() async {
      ref.invalidate(typicalRangeProvider(symbol));
      ref.invalidate(ruleBasedSetupsProvider);
      ref.invalidate(triadBoardProvider);
    }

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(
              title: l10n.aiInsightsTitle,
              back: const PageBackButton(),
              actions: [if (simulated) const Center(child: SourceTag(SourceKind.demo))],
            ),
            Expanded(
              child: RefreshIndicator(
                onRefresh: refresh,
                color: context.colors.accent,
                child: ListView(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.xxl),
                  children: [
                    Text(l10n.aiInsightsIntro, style: context.textTheme.bodyMedium),
                    const SizedBox(height: AppSpacing.md),
                    const _TypicalRangeCard(),
                    const SizedBox(height: AppSpacing.md),
                    const _RuleSetupsCard(),
                    const SizedBox(height: AppSpacing.md),
                    const _TriadCard(),
                  ],
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// عنوان القسم
class _SectionTitle extends StatelessWidget {
  const _SectionTitle(this.title, {this.subtitle});

  final String title;
  final String? subtitle;

  @override
  Widget build(BuildContext context) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Semantics(header: true, child: Text(title, style: context.textTheme.titleMedium)),
          if (subtitle != null) ...[
            const SizedBox(height: AppSpacing.xxs),
            Text(subtitle!, style: context.textTheme.bodySmall),
          ],
        ],
      );
}

/// حالة تحميل/خطأ موحّدة لكل قسم
Widget _section<T>(BuildContext context, AsyncValue<T> value, VoidCallback retry, Widget Function(T) data) {
  final l10n = AppLocalizations.of(context)!;
  return value.when(
    skipLoadingOnRefresh: false,
    loading: () => Semantics(label: l10n.loading, child: const Skeleton(height: AppSpacing.huge * 2)),
    error: (_, __) => ErrorState(message: l10n.aiSectionError, onRetry: retry),
    data: data,
  );
}

class _TypicalRangeCard extends ConsumerWidget {
  const _TypicalRangeCard();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final symbol = ref.watch(typicalRangeSymbolProvider);
    final value = ref.watch(typicalRangeProvider(symbol));
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(l10n.typicalRangeTitle, subtitle: l10n.typicalRangeWindow),
          const SizedBox(height: AppSpacing.sm),
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xs,
            children: [
              for (final s in kProductSymbols)
                ChoiceChip(
                  label: Text(s),
                  selected: s == symbol,
                  onSelected: (_) => ref.read(typicalRangeSymbolProvider.notifier).state = s,
                ),
            ],
          ),
          const SizedBox(height: AppSpacing.sm),
          _section<TypicalRange?>(
            context,
            value,
            () => ref.invalidate(typicalRangeProvider(symbol)),
            (range) => _TypicalRangeBody(range: range),
          ),
        ],
      ),
    );
  }
}

class _TypicalRangeBody extends StatelessWidget {
  const _TypicalRangeBody({required this.range});

  final TypicalRange? range;

  static String _pct(double? v) => v == null ? '—' : Formatters.plainPercent(v);
  static String _usd(double? v) => v == null ? '—' : Formatters.grouped(v, decimals: 2);
  static String _span(Quantiles? q, String Function(double?) f) => q == null ? '—' : '${f(q.p20)} – ${f(q.p80)}';

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final r = range;
    if (r == null) return Text(l10n.typicalRangeNoInstrument, style: context.textTheme.bodyMedium);
    if (!r.published) {
      final why = switch (r.reason) {
        'before_window' => l10n.typicalRangeBeforeWindow,
        'weekend' => l10n.typicalRangeWeekend,
        _ => l10n.typicalRangeNotReceived,
      };
      return Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(l10n.typicalRangePending(r.day), style: context.textTheme.titleSmall),
          const SizedBox(height: AppSpacing.xxs),
          Text(why, style: context.textTheme.bodySmall),
        ],
      );
    }
    final ar = Localizations.localeOf(context).languageCode == 'ar';
    final label = ar ? (r.levelLabelAr ?? r.levelLabelEn) : (r.levelLabelEn ?? r.levelLabelAr);
    Widget stat(String title, String value, String? hint) => Padding(
          padding: const EdgeInsets.only(bottom: AppSpacing.sm),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title, style: context.textTheme.labelMedium!.copyWith(color: context.colors.fg2)),
              Text(value, style: context.textTheme.titleMedium),
              if (hint != null) Text(hint, style: context.textTheme.bodySmall),
            ],
          ),
        );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (label != null) ...[
          Chip(label: Text(label), visualDensity: VisualDensity.compact),
          const SizedBox(height: AppSpacing.xs),
        ],
        stat(l10n.typicalRangeMove, _pct(r.movePct), l10n.typicalRangeMoveHint),
        stat(l10n.typicalRangePct, _span(r.rangePct, _pct), l10n.typicalRangeMedian(_pct(r.rangePct?.p50))),
        if (r.rangeUsd != null)
          stat(l10n.typicalRangeUsd, _span(r.rangeUsd, _usd), l10n.typicalRangeMedian(_usd(r.rangeUsd?.p50))),
        Text(l10n.typicalRangeNote, style: context.textTheme.bodySmall),
      ],
    );
  }
}

String _when(DateTime t) {
  final local = t.toLocal();
  String two(int v) => v.toString().padLeft(2, '0');
  return '${local.year}-${two(local.month)}-${two(local.day)} ${two(local.hour)}:${two(local.minute)}';
}

class _RuleSetupsCard extends ConsumerWidget {
  const _RuleSetupsCard();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(l10n.ruleSetupsTitle, subtitle: l10n.ruleSetupsNote),
          const SizedBox(height: AppSpacing.sm),
          _section<List<RuleBasedSetup>>(
            context,
            ref.watch(ruleBasedSetupsProvider),
            () => ref.invalidate(ruleBasedSetupsProvider),
            (setups) => setups.isEmpty
                ? Text(l10n.ruleSetupsEmpty, style: context.textTheme.bodyMedium)
                : Column(
                    children: [
                      for (final s in setups)
                        ListTile(
                          contentPadding: EdgeInsets.zero,
                          dense: true,
                          leading: Icon(
                            s.direction == 'buy' ? Icons.north_east_rounded : Icons.south_east_rounded,
                            color: s.direction == 'buy' ? c.up : c.down,
                          ),
                          title: Text('${s.symbol} · ${s.timeframe} · ${s.direction == 'buy' ? l10n.setupBuy : l10n.setupSell}'),
                          subtitle: Text(_when(s.generatedAt)),
                          trailing: Text(
                            switch (s.outcome) {
                              'tp_hit' => l10n.outcomeTp,
                              'sl_hit' => l10n.outcomeSl,
                              'expired' => l10n.outcomeExpired,
                              _ => l10n.outcomeOpen,
                            },
                            style: context.textTheme.labelMedium,
                          ),
                        ),
                    ],
                  ),
          ),
        ],
      ),
    );
  }
}

class _TriadCard extends ConsumerWidget {
  const _TriadCard();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final value = ref.watch(triadBoardProvider);
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          _SectionTitle(l10n.triadTitle, subtitle: value.valueOrNull?.advisory),
          const SizedBox(height: AppSpacing.sm),
          _section<TriadBoard>(
            context,
            value,
            () => ref.invalidate(triadBoardProvider),
            (board) => board.isEmpty
                ? Text(l10n.triadEmpty, style: context.textTheme.bodyMedium)
                : Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      if (board.open.isNotEmpty) ...[
                        Text(l10n.triadOpen, style: context.textTheme.titleSmall),
                        for (final s in board.open) _TriadTile(signal: s),
                        const SizedBox(height: AppSpacing.sm),
                      ],
                      if (board.closed.isNotEmpty) ...[
                        Text(l10n.triadClosed, style: context.textTheme.titleSmall),
                        for (final s in board.closed) _TriadTile(signal: s),
                      ],
                    ],
                  ),
          ),
        ],
      ),
    );
  }
}

class _TriadTile extends StatelessWidget {
  const _TriadTile({required this.signal});

  final TriadSignal signal;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final s = signal;
    final state = s.expired
        ? l10n.triadExpired
        : switch (s.state) {
            'open' => l10n.triadOpened,
            'skipped' => l10n.triadSkipped,
            'closed' => l10n.triadClosedState,
            _ => l10n.triadSignalled,
          };
    String num(double v) => Formatters.grouped(v, decimals: 2);
    final details = [
      if (s.entryPrice != null) l10n.triadEntry(num(s.entryPrice!)) else if (s.refPrice != null) l10n.triadRef(num(s.refPrice!)),
      if (s.slDist != null) l10n.triadStopDist(num(s.slDist!)),
      if (s.exitReason != null)
        l10n.triadExit(switch (s.exitReason) {
          'sl' => l10n.exitSl,
          'tp' => l10n.exitTp,
          'time' => l10n.exitTime,
          _ => l10n.exitManual,
        }),
      _when(s.lastTs),
    ];
    final side = s.side == null ? '' : ' · ${s.side == 'buy' ? l10n.setupBuy : l10n.setupSell}';
    return ListTile(
      contentPadding: EdgeInsets.zero,
      dense: true,
      leading: Icon(
        s.side == 'sell' ? Icons.south_east_rounded : Icons.north_east_rounded,
        color: s.side == null ? c.fg3 : (s.side == 'buy' ? c.up : c.down),
      ),
      title: Text('${s.symbol}$side · $state'),
      subtitle: Text(details.join(' · ')),
      trailing: s.r == null
          ? null
          : Text(
              l10n.triadR(Formatters.trimZeros(s.r!.toStringAsFixed(2))),
              style: context.textTheme.labelLarge!.copyWith(color: s.r! >= 0 ? c.up : c.down),
            ),
    );
  }
}
