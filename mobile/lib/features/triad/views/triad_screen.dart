import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/segment_label.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../signals/widgets/ai_setup_widgets.dart' show aiSignedR, aiSignedRLabel;
import '../models/triad_models.dart';
import '../view_models/triad_view_models.dart';
import '../widgets/triad_parts.dart';

/// MOBILE-TRIAD: صفقات TRIAD على الحساب التجريبي. سطر الحالة تحت العنوان،
/// شريط "المفتوحة / المغلقة"، وكل قائمة بتسحب للتحديث وبتجيب صفحات. المغلقة:
/// مصدر النتائج (حساب تجريبي / تداول ورقي / الكل) مع سطر شرح، وملخص النتائج
/// فوق القائمة. بالآخر كتلة "حساب تجريبي، مش نصيحة".
class TriadScreen extends ConsumerStatefulWidget {
  const TriadScreen({super.key});

  @override
  ConsumerState<TriadScreen> createState() => _TriadScreenState();
}

class _TriadScreenState extends ConsumerState<TriadScreen> {
  bool _closed = false;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.triadTitle, back: const PageBackButton(), icon: Icons.memory_rounded),
            Padding(
              padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.sm),
              child: const TriadStatusText(),
            ),
            Padding(
              padding: EdgeInsets.fromLTRB(gutter, 0, gutter, AppSpacing.sm),
              child: SegmentedButton<bool>(
                showSelectedIcon: false,
                segments: [
                  ButtonSegment(value: false, label: SegmentLabel(l10n.triadTabOpen)),
                  ButtonSegment(value: true, label: SegmentLabel(l10n.triadTabClosed)),
                ],
                selected: {_closed},
                onSelectionChanged: (selection) {
                  AppHaptics.selection();
                  setState(() => _closed = selection.first);
                },
              ),
            ),
            Expanded(
              child: IndexedStack(
                index: _closed ? 1 : 0,
                children: [
                  const _TriadListView(list: TriadList.open),
                  _ClosedTab(active: _closed),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// المغلقة: القائمة حسب المصدر المختار (ما بتنحمّل لحد ما ينفتح التبويب)
class _ClosedTab extends ConsumerWidget {
  const _ClosedTab({required this.active});

  final bool active;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (!active) return const SizedBox.shrink();
    return _TriadListView(list: ref.watch(triadClosedSourceProvider));
  }
}

/// قائمة واحدة (المفتوحة، أو مغلقة بمصدر) بصفحات + السحب للتحديث
class _TriadListView extends ConsumerWidget {
  const _TriadListView({required this.list});

  final TriadList list;

  /// الصفحة الجاية بتنطلب لما يبقى هالعدد تحت
  static const int _prefetch = 5;

  bool get _isClosed => list != TriadList.open;

  Future<void> _refresh(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.triadRefreshOffline)));
      return;
    }
    ref.invalidate(triadStatusProvider);
    try {
      await ref.read(triadListProvider(list).notifier).refresh();
    } catch (_) {
      // بلا قيمة: الشاشة بتعرض الخطأ؛ مع قيمة قديمة: سناك بار
      if (context.mounted && ref.read(triadListProvider(list)).hasValue) {
        messenger
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text(l10n.triadRefreshFailed)));
      }
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final async = ref.watch(triadListProvider(list));
    final vm = ref.read(triadListProvider(list).notifier);
    final enabled = ref.watch(triadStatusProvider).valueOrNull?.enabled ?? true;
    final data = async.valueOrNull;
    final items = data?.items ?? const <TriadSetup>[];

    final head = <Widget>[
      if (_isClosed) ...[
        _SourcePicker(selected: list),
        const SizedBox(height: AppSpacing.md),
      ],
    ];
    if (data == null) {
      head.add(async.hasError && !async.isLoading
          ? TriadFailureView(error: async.error!, onRetry: () => ref.invalidate(triadListProvider(list)))
          : LoadingRegion(
              child: Column(
                children: [
                  for (var i = 0; i < 3; i++) ...[
                    if (i > 0) const SizedBox(height: AppSpacing.sm),
                    const Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
                  ],
                ],
              ),
            ));
    } else {
      if (_isClosed) {
        head
          ..add(_SummaryCard(summary: data.summary ?? TriadSummary.empty, source: list))
          ..add(const SizedBox(height: AppSpacing.md));
      }
      if (items.isEmpty) {
        head.add(!enabled
            ? EmptyState(icon: Icons.pause_circle_outline_rounded, title: l10n.triadOffTitle, message: l10n.triadOffBody)
            : _isClosed
                ? EmptyState(icon: Icons.history_rounded, title: l10n.triadClosedEmptyTitle, message: l10n.triadClosedEmptyBody)
                : EmptyState(
                    illustrated: true,
                    icon: Icons.memory_rounded,
                    title: l10n.triadOpenEmptyTitle,
                    message: l10n.triadOpenEmptyBody,
                  ));
      }
    }
    final footer = data != null && (data.hasMore || data.loadingMore || data.moreFailed);
    final rows = items.length + (footer ? 1 : 0);

    return RefreshIndicator(
      onRefresh: () => _refresh(context, ref),
      color: context.colors.accent,
      child: ListView.builder(
        key: PageStorageKey('triad-${list.name}'),
        physics: const AlwaysScrollableScrollPhysics(),
        padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
        itemCount: head.length + rows + 1,
        itemBuilder: (context, i) {
          if (i < head.length) return head[i];
          final index = i - head.length;
          if (index == rows) return const TriadDisclaimer();
          if (index >= items.length) return TriadMoreFooter(failed: data!.moreFailed, onRetry: vm.retryMore);
          if (index >= items.length - _prefetch && data!.hasMore && !data.loadingMore && !data.moreFailed) {
            WidgetsBinding.instance.addPostFrameCallback((_) => vm.loadMore());
          }
          final setup = items[index];
          return Padding(
            padding: EdgeInsets.only(top: index == 0 ? 0 : AppSpacing.sm),
            child: _isClosed
                ? TriadClosedRow(setup: setup, showSource: list == TriadList.all)
                : TriadOpenCard(setup: setup),
          );
        },
      ),
    );
  }
}

/// مصدر النتائج: ثلاث شرائح + سطر شرح للمختار
class _SourcePicker extends ConsumerWidget {
  const _SourcePicker({required this.selected});

  final TriadList selected;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(header: true, child: Text(l10n.triadSourceTitle, style: context.textTheme.labelLarge!.copyWith(color: c.fg2))),
        const SizedBox(height: AppSpacing.xs),
        Wrap(
          spacing: AppSpacing.xs,
          runSpacing: AppSpacing.xs,
          children: [
            for (final source in TriadList.closedSources)
              ChoiceChip(
                label: Text(triadSourceText(l10n, source)),
                selected: source == selected,
                onSelected: (_) {
                  AppHaptics.selection();
                  ref.read(triadClosedSourceProvider.notifier).state = source;
                },
              ),
          ],
        ),
        const SizedBox(height: AppSpacing.xs),
        Semantics(
          liveRegion: true,
          child: Text(triadSourceHelp(l10n, selected), style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
        ),
      ],
    );
  }
}

/// سجل النتائج: الصفقات، رابحة / خاسرة، مجموع R، متوسط R، وربح الحساب التجريبي
/// (بس مع "حساب تجريبي" و"الكل"؛ بالتداول الورقي ما في ربح بالدولار، فمخفي بدل 0).
/// صفّين من مربعين + الربح بصف لحالو، والرقم مع وحدته ما بينكسر (المربع بيطول).
class _SummaryCard extends StatelessWidget {
  const _SummaryCard({required this.summary, required this.source});

  final TriadSummary summary;
  final TriadList source;

  bool get _showProfit => source == TriadList.demoAccount || source == TriadList.all;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final unit = UnitText(l10n);
    Color? signColor(double v) => v > 0 ? c.up : (v < 0 ? c.down : null);
    final mean = summary.meanR;
    final wl = triadKeepTogether('${summary.wins} / ${summary.losses}');
    final profit = unit.moneyCode(summary.profitUsd, 'USD', signed: true);
    final tiles = [
      StatTileData(
        icon: Icons.receipt_long_outlined,
        value: '${summary.trades}',
        label: l10n.triadTrades,
        spoken: '${l10n.triadTrades}: ${summary.trades}',
      ),
      StatTileData(
        icon: Icons.balance_rounded,
        value: wl,
        label: l10n.triadWinsLosses,
        spoken: '${l10n.triadWinsLosses}: ${summary.wins} / ${summary.losses}',
      ),
      StatTileData(
        icon: Icons.functions_rounded,
        value: triadKeepTogether(aiSignedR(summary.totalR)),
        label: l10n.triadTotalR,
        spoken: '${l10n.triadTotalR}: ${aiSignedRLabel(l10n, summary.totalR)}',
        valueColor: signColor(summary.totalR),
      ),
      StatTileData(
        icon: Icons.show_chart_rounded,
        value: mean == null ? l10n.triadNoValue : triadKeepTogether(aiSignedR(mean)),
        label: l10n.triadMeanR,
        spoken: '${l10n.triadMeanR}: ${mean == null ? l10n.triadNoValue : aiSignedRLabel(l10n, mean)}',
        valueColor: mean == null ? null : signColor(mean),
      ),
      // ربح الحساب التجريبي بس (مبلغ افتراضي، مش أموال حقيقية)
      if (_showProfit)
        StatTileData(
          icon: Icons.science_outlined,
          value: triadKeepTogether(stripBidiIsolates(profit)),
          label: l10n.triadProfitDemo,
          spoken: stripBidiIsolates('${l10n.triadProfitDemo}: $profit'),
          valueColor: signColor(summary.profitUsd),
        ),
    ];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(header: true, child: Text(l10n.triadSummaryTitle, style: context.textTheme.titleMedium)),
        const SizedBox(height: AppSpacing.sm),
        StatTiles(tiles: tiles.sublist(0, 2), perRow: 2),
        const SizedBox(height: AppSpacing.sm),
        StatTiles(tiles: tiles.sublist(2, 4), perRow: 2),
        if (tiles.length > 4) ...[
          const SizedBox(height: AppSpacing.sm),
          StatTiles(tiles: tiles.sublist(4), perRow: 1),
        ],
      ],
    );
  }
}
