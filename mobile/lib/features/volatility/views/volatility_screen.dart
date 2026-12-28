import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/not_advice_notice.dart';
import '../../../core/widgets/page_header.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../../coach/widgets/coach_format.dart' show CoachPill;
import '../../markets/widgets/saved_data_status.dart';
import '../models/volatility_models.dart';
import '../view_models/volatility_view_models.dart';
import '../widgets/volatility_history_chart.dart';
import '../widgets/volatility_parts.dart';

/// MOBILE-VOLATILITY: تفاصيل حركة اليوم (من كرت الـ Home): أرقام اليوم (الأدنى /
/// المعتاد / الأعلى)، تكاليف التداول لما موجودة، أخبار اليوم، ملاحظة "تقدير
/// إحصائي، مش نصيحة"، وسجل الأيام (صفحات) مع رسم المدى الوسيط. السحب للتحديث.
class VolatilityScreen extends ConsumerWidget {
  const VolatilityScreen({super.key});

  /// الصفحة الجاية بتنطلب لما يبقى هالعدد من الأيام تحت
  static const int _prefetch = 5;

  Future<void> _refresh(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context)!;
    final messenger = ScaffoldMessenger.of(context);
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.volRefreshOffline)));
      return;
    }
    final results = await Future.wait<bool>([
      ref.read(volatilityTodayProvider.notifier).refresh().then((_) => true, onError: (_) => false),
      ref.read(volatilityHistoryProvider.notifier).refresh().then((_) => true, onError: (_) => false),
    ]);
    if (results.every((ok) => ok) || !context.mounted) return;
    // الفشل والقيمة القديمة ظاهرة: سناك بار (بلا قيمة: الشاشة بتعرض الخطأ)
    if (ref.read(volatilityTodayProvider).hasValue) {
      messenger
        ..hideCurrentSnackBar()
        ..showSnackBar(SnackBar(content: Text(l10n.volRefreshFailed)));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final gutter = AppSpacing.gutter(context);
    final today = ref.watch(volatilityTodayProvider);
    final history = ref.watch(volatilityHistoryProvider);
    final historyVm = ref.read(volatilityHistoryProvider.notifier);
    final c = context.colors;

    final value = today.valueOrNull;
    final List<Widget> head = [
      if (value is VolatilityReady) SavedDataStatus(updatedAt: value.savedAt),
      if (value is VolatilityReady) ..._readySections(context, value.value)
      else if (value is VolatilityPending)
        _PendingCard(pending: value)
      else if (today.hasError && !today.isLoading)
        VolatilityFailureView(error: today.error!, onRetry: () => ref.invalidate(volatilityTodayProvider))
      else
        const LoadingRegion(
          child: Column(
            children: [
              Skeleton(height: AppSpacing.huge * 3, radius: AppRadii.card),
              SizedBox(height: AppSpacing.lg),
              Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card),
            ],
          ),
        ),
      const SizedBox(height: AppSpacing.lg),
      Text(l10n.volEstimateNote, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
      const SizedBox(height: AppSpacing.xs),
      const NotAdviceNotice(),
      const SizedBox(height: AppSpacing.xl),
      Semantics(header: true, child: Text(l10n.volHistoryTitle, style: context.textTheme.titleMedium)),
      const SizedBox(height: AppSpacing.sm),
    ];

    final data = history.valueOrNull;
    final items = data?.items ?? const <VolatilityDay>[];
    if (data == null) {
      head.add(history.hasError && !history.isLoading
          ? VolatilityFailureView(error: history.error!, onRetry: () => ref.invalidate(volatilityHistoryProvider))
          : const LoadingRegion(child: Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card)));
    } else if (items.isEmpty) {
      head.add(Text(l10n.volHistoryEmpty, style: context.textTheme.bodyMedium!.copyWith(color: c.fg2)));
    } else {
      final points = volatilityChartPoints(items);
      if (VolatilityHistoryChart.visible(points)) {
        head
          ..add(AppCard(child: VolatilityHistoryChart(points: points)))
          ..add(const SizedBox(height: AppSpacing.sm));
      }
    }
    final footer = data != null && (data.hasMore || data.loadingMore || data.moreFailed);

    return Scaffold(
      body: SafeArea(
        bottom: false,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            PageHeader(title: l10n.volTitle, back: const PageBackButton(), icon: Icons.speed_outlined),
            Expanded(
              child: RefreshIndicator(
                onRefresh: () => _refresh(context, ref),
                color: c.accent,
                child: ListView.builder(
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: EdgeInsets.fromLTRB(gutter, AppSpacing.xs, gutter, AppSpacing.xxl),
                  itemCount: head.length + items.length + (footer ? 1 : 0),
                  itemBuilder: (context, i) {
                    if (i < head.length) return head[i];
                    final index = i - head.length;
                    if (index >= items.length) {
                      return _MoreFooter(failed: data!.moreFailed, onRetry: historyVm.retryMore);
                    }
                    if (index >= items.length - _prefetch &&
                        data!.hasMore &&
                        !data.loadingMore &&
                        !data.moreFailed) {
                      WidgetsBinding.instance.addPostFrameCallback((_) => historyVm.loadMore());
                    }
                    return Padding(
                      padding: EdgeInsets.only(top: index == 0 ? 0 : AppSpacing.xs),
                      child: _HistoryRow(day: items[index]),
                    );
                  },
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  List<Widget> _readySections(BuildContext context, VolatilityDay day) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final costLabel = day.costRegime?.stateLabel;
    return [
      _TodayCard(day: day),
      if (costLabel != null) ...[
        const SizedBox(height: AppSpacing.sm),
        AppCard(
          semanticLabel: '${l10n.volCostRegime}: ${costLabel.of(Localizations.localeOf(context).languageCode)}',
          child: ExcludeSemantics(
            child: Row(
              children: [
                Icon(Icons.receipt_long_outlined, size: AppSizes.iconMd, color: c.fg2),
                const SizedBox(width: AppSpacing.sm),
                Expanded(child: Text(l10n.volCostRegime, style: context.textTheme.bodyMedium)),
                const SizedBox(width: AppSpacing.xs),
                Flexible(
                  child: Text(
                    costLabel.of(Localizations.localeOf(context).languageCode),
                    style: context.textTheme.labelLarge,
                    textAlign: TextAlign.end,
                  ),
                ),
              ],
            ),
          ),
        ),
      ],
      const SizedBox(height: AppSpacing.lg),
      Semantics(header: true, child: Text(l10n.volNewsTitle, style: context.textTheme.titleMedium)),
      const SizedBox(height: AppSpacing.sm),
      if (day.news.isEmpty)
        Text(l10n.volNewsEmpty, style: context.textTheme.bodyMedium!.copyWith(color: c.fg2))
      else
        AppCard(
          padding: EdgeInsets.zero,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              for (final (i, news) in day.news.indexed) ...[
                if (i > 0) Divider(height: AppSizes.hairline, thickness: AppSizes.hairline, color: c.hairline),
                _NewsRow(news: news),
              ],
            ],
          ),
        ),
    ];
  }
}

/// أرقام اليوم: المستوى، "≈ X اليوم"، الشريط، الأدنى / المعتاد / الأعلى، النسبة،
/// الشرح، نافذة اليوم بتوقيت الهاتف، "ثابت طوال اليوم"
class _TodayCard extends StatelessWidget {
  const _TodayCard({required this.day});

  final VolatilityDay day;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final unit = UnitText(l10n);
    final headline = volHeadline(context, day);
    final usd = day.rangeUsd;
    final pct = day.medianPct;
    final secondary = context.textTheme.bodySmall!.copyWith(color: c.fg2);

    StatTileData tile(IconData icon, String label, double? v) => StatTileData(
          icon: icon,
          label: label,
          value: v == null ? l10n.volNoValue : volAmount(unit, v),
          spoken: stripBidiIsolates('$label: ${v == null ? l10n.volNoValue : volAmount(unit, v)}'),
        );

    return AppCard(
      highlight: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xxs,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              Text(calendarDayWithDate(context, volDisplayDay(day.day)), style: context.textTheme.labelLarge),
              if (day.levelLabel case final level?) VolLevelChip(level),
            ],
          ),
          if (headline != null) ...[
            const SizedBox(height: AppSpacing.xs),
            Text(headline, style: context.textTheme.titleLarge),
          ],
          if (usd != null && usd.medianOrBand) ...[
            const SizedBox(height: AppSpacing.sm),
            Semantics(
              label: volBandSpoken(context, usd),
              child: MoveBandBar(range: usd),
            ),
            const SizedBox(height: AppSpacing.sm),
            StatTiles(tiles: [
              tile(Icons.south_rounded, l10n.volLower, usd.p20),
              tile(Icons.horizontal_rule_rounded, l10n.volTypical, usd.p50),
              tile(Icons.north_rounded, l10n.volUpper, usd.p80),
            ]),
            const SizedBox(height: AppSpacing.xs),
            Text(l10n.volBandExplain, style: secondary),
          ],
          if (pct != null) ...[
            const SizedBox(height: AppSpacing.xs),
            Text(l10n.volPctOfPrice(unit.percent(pct)), style: context.textTheme.bodyMedium),
          ],
          const SizedBox(height: AppSpacing.xs),
          Text(l10n.volRangeNote, style: secondary),
          const SizedBox(height: AppSpacing.sm),
          Text(volWindowText(context, day.day), style: secondary),
          Text(
            [
              l10n.volFixedForDay,
              if (day.createdAt case final at?) l10n.volCalculatedAt(calendarClock(context, at)),
            ].join(' · '),
            style: secondary,
          ),
        ],
      ),
    );
  }
}

extension on Quantiles {
  /// في شي يستاهل يتعرض كأرقام (الحدّين أو الوسيط)
  bool get medianOrBand => hasBand || p50 != null;
}

/// اليوم لسّا ما إلو قيمة: سطر هادي حسب السبب
class _PendingCard extends StatelessWidget {
  const _PendingCard({required this.pending});

  final VolatilityPending pending;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final icon = switch (pending.reason) {
      PendingReason.weekend => Icons.weekend_outlined,
      PendingReason.beforeWindow => Icons.schedule_rounded,
      PendingReason.notReceived => Icons.hourglass_empty_rounded,
    };
    return AppCard(
      highlight: true,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          ExcludeSemantics(child: Icon(icon, size: AppSizes.iconMd, color: c.fg2)),
          const SizedBox(width: AppSpacing.sm),
          Expanded(child: Text(volPendingText(context, pending), style: context.textTheme.bodyMedium)),
        ],
      ),
    );
  }
}

/// خبر من أخبار اليوم: الوقت (توقيت الهاتف) + العنوان + "رئيسي"
class _NewsRow extends StatelessWidget {
  const _NewsRow({required this.news});

  final VolatilityNews news;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final time = calendarClock(context, news.at);
    return Semantics(
      container: true,
      label: [time, news.title, if (news.top3) l10n.volNewsTop].join(', '),
      excludeSemantics: true,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Wrap(
              spacing: AppSpacing.xs,
              runSpacing: AppSpacing.xxs,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(time, style: context.textTheme.labelLarge!.copyWith(color: c.fg2)),
                if (news.top3) CoachPill(text: l10n.volNewsTop, color: c.accent),
              ],
            ),
            const SizedBox(height: AppSpacing.xxs),
            Text(news.title, style: context.textTheme.bodyMedium),
          ],
        ),
      ),
    );
  }
}

/// يوم بالسجل: التاريخ + المستوى + "≈ X · غالبًا بين … و…"
class _HistoryRow extends StatelessWidget {
  const _HistoryRow({required this.day});

  final VolatilityDay day;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final date = calendarDayWithDate(context, volDisplayDay(day.day));
    final level = volLevelText(context, day.levelLabel);
    final headline = volHeadlineFor(context, day), band = volBandText(context, day.rangeUsd);
    final lines = [if (headline != null) headline, if (band != null) band];
    return AppCard(
      semanticLabel: stripBidiIsolates([date, if (level != null) level, ...lines].join(', ')),
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      child: ExcludeSemantics(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Wrap(
              spacing: AppSpacing.xs,
              runSpacing: AppSpacing.xxs,
              crossAxisAlignment: WrapCrossAlignment.center,
              children: [
                Text(date, style: context.textTheme.labelLarge),
                if (day.levelLabel case final label?) VolLevelChip(label),
              ],
            ),
            if (lines.isNotEmpty) ...[
              const SizedBox(height: AppSpacing.xxs),
              Text(UnitText.join(lines), style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
            ],
          ],
        ),
      ),
    );
  }
}

/// "≈ X" بلا "اليوم" للسجل (الوسيط بالدولار، وإلا بالنسبة)
String? volHeadlineFor(BuildContext context, VolatilityDay day) {
  final unit = UnitText(AppLocalizations.of(context)!);
  if (day.medianUsd case final usd?) return '≈ ${volAmount(unit, usd)}';
  if (day.medianPct case final pct?) return '≈ ${unit.percent(pct)}';
  return null;
}

class _MoreFooter extends StatelessWidget {
  const _MoreFooter({required this.failed, required this.onRetry});

  final bool failed;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    if (!failed) {
      return Padding(
        padding: const EdgeInsets.only(top: AppSpacing.xs),
        child: LoadingRegion(
          child: Semantics(
            label: l10n.volLoadingMore,
            child: const Skeleton(height: AppSpacing.huge, radius: AppRadii.card),
          ),
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.md),
      child: Column(
        children: [
          Text(l10n.volMoreFailed, style: context.textTheme.bodyMedium, textAlign: TextAlign.center),
          AppButton.ghost(label: l10n.tryAgain, icon: Icons.refresh_rounded, compact: true, onPressed: onRetry),
        ],
      ),
    );
  }
}
