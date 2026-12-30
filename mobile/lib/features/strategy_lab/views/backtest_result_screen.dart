import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/page_header.dart';
import '../../../l10n/app_localizations.dart';
import '../../apex/widgets/backtest_audit_card.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../markets/data/market_status.dart';
import '../models/strategy_lab_models.dart';
import '../view_models/strategy_lab_providers.dart';
import '../widgets/backtest_compare_widgets.dart';
import '../widgets/my_strategies_section.dart';
import '../widgets/strategy_lab_text.dart';
import '../widgets/strategy_lab_widgets.dart';

/// R7c: نتيجة اختبار (من "Past backtests"): نفس قطع المختبر. شغّال = التقدّم
/// + إلغاء (السؤال بس طول ما الشاشة ظاهرة)، مكتمل = الأرقام + المنحنى + الصفقات.
class BacktestResultScreen extends ConsumerStatefulWidget {
  const BacktestResultScreen({super.key, required this.backtestId});

  final String backtestId;

  @override
  ConsumerState<BacktestResultScreen> createState() => _BacktestResultScreenState();
}

class _BacktestResultScreenState extends ConsumerState<BacktestResultScreen> {
  bool _cancelling = false;
  BacktestRun? _last;
  BacktestQueueWait _wait = BacktestQueueWait.none;
  bool _exporting = false;

  /// MOBILE-14: «تصدير الصفقات (CSV)» → قائمة المشاركة؛ الخطأ = سطر هادي
  Future<void> _export() async {
    final l10n = AppLocalizations.of(context)!;
    setState(() => _exporting = true);
    try {
      await exportTradesCsv(ref, widget.backtestId);
    } catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context)
          ..hideCurrentSnackBar()
          ..showSnackBar(SnackBar(content: Text(exportErrorText(l10n, error))));
      }
    } finally {
      if (mounted) setState(() => _exporting = false);
    }
  }

  Future<void> _cancel() async {
    final l10n = AppLocalizations.of(context)!;
    setState(() => _cancelling = true);
    try {
      await ref.read(backtestJobProvider(widget.backtestId).notifier).cancel();
    } catch (error) {
      if (mounted) {
        final now = ref.read(marketNowProvider)();
        ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(backtestErrorText(context, l10n, error, now))));
      }
    } finally {
      if (mounted) setState(() => _cancelling = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final visible = TickerMode.valuesOf(context).enabled;
    final precision = ref.watch(goldInstrumentProvider).valueOrNull?.precision ?? 2;
    final now = ref.read(marketNowProvider)();

    AsyncValue<BacktestRun>? job;
    if (visible) {
      _wait = ref.watch(backtestQueueWaitProvider(widget.backtestId));
      final watched = ref.watch(backtestJobProvider(widget.backtestId));
      job = watched;
      if (watched.valueOrNull case final run?) _last = run;
    }
    final run = job?.valueOrNull ?? _last;

    final List<Widget> slivers;
    if (run != null) {
      final params = <String, double>{for (final e in run.params.entries) e.key: e.value};
      final info = ref.watch(strategyCatalogProvider).valueOrNull?.byKey(run.strategyKey);
      // R7d: استراتيجية المستخدم = اسمها (القائمة / لقطة الاختبار / "استراتيجية مخصّصة")
      final name = info == null ? runStrategyName(l10n, ref, run) : strategyDisplayName(l10n, info, params);
      final period = [
        if (run.timeframe case final tf?) '${tf.label} · ${l10n.goldName}',
        if ((run.start, run.end) case (final s?, final e?)) '${labDate(context, s)} – ${labDate(context, e)}',
      ];
      slivers = [
        SliverToBoxAdapter(
          child: Semantics(
            container: true,
            label: [name, ...period].join(', '),
            excludeSemantics: true,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const RuleBasedTag(),
                const SizedBox(height: AppSpacing.xs),
                Text(name, style: context.textTheme.titleMedium),
                for (final line in period) Text(line, style: context.textTheme.bodySmall),
              ],
            ),
          ),
        ),
        ...backtestResultSlivers(
          context,
          ref,
          run: run,
          precision: precision,
          onCancel: _cancel,
          cancelling: _cancelling,
          wait: _wait,
          onKeepWaiting: () => ref.read(backtestQueueWaitProvider(widget.backtestId).notifier).keepWaiting(),
        ),
        if (run.status == BacktestStatus.completed) ...[
          SliverPadding(
            padding: const EdgeInsets.only(top: AppSpacing.md),
            sliver: SliverToBoxAdapter(
              child: AppButton.secondary(
                label: l10n.labExportCsv,
                icon: Icons.ios_share_rounded,
                expand: true,
                loading: _exporting,
                onPressed: _exporting ? null : _export,
              ),
            ),
          ),
          SliverPadding(
            padding: const EdgeInsets.only(top: AppSpacing.md),
            sliver: SliverToBoxAdapter(child: BacktestAuditCard(backtestId: widget.backtestId)),
          ),
        ],
      ];
    } else if (job?.hasError ?? false) {
      final error = job!.error!;
      final offline = error is ApiException && error.isOffline;
      slivers = [
        SliverToBoxAdapter(
          child: offline
              ? EmptyState(
                  icon: Icons.cloud_off_rounded,
                  title: l10n.subsOfflineTitle,
                  message: l10n.labOffline,
                  actionLabel: l10n.tryAgain,
                  onAction: () => ref.invalidate(backtestJobProvider(widget.backtestId)),
                )
              : ErrorState(
                  message: backtestErrorText(context, l10n, error, now),
                  onRetry: () => ref.invalidate(backtestJobProvider(widget.backtestId)),
                ),
        ),
      ];
    } else {
      slivers = [const SliverToBoxAdapter(child: LoadingRegion(child: Skeleton(height: AppSpacing.huge * 4, radius: AppRadii.card)))];
    }

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.labResultTitle, back: const PageBackButton(), icon: Icons.science_outlined),
            Expanded(
              child: CustomScrollView(
                slivers: [
                  SliverPadding(padding: EdgeInsets.symmetric(horizontal: gutter), sliver: SliverMainAxisGroup(slivers: slivers)),
                  SliverPadding(
                    padding: EdgeInsets.fromLTRB(gutter, AppSpacing.lg, gutter, AppSpacing.xxl),
                    sliver: const SliverToBoxAdapter(child: NotAdviceNotice()),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
