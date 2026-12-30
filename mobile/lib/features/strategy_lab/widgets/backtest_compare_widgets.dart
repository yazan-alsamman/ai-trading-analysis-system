import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:syncfusion_flutter_charts/charts.dart';

import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_card.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../models/backtest_compare.dart';
import '../models/strategy_lab_models.dart';
import '../view_models/strategy_lab_providers.dart';
import 'my_strategies_section.dart';
import 'strategy_lab_text.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-14: قطع شاشة المقارنة: ألوان الخطوط (من ألوان الثيم والرسوم الموجودة،
// كل خط كمان بنمط متقطّع مختلف = مش بس اللون)، رسم رأس المال المطبّع، جدول الأرقام.
// ═══════════════════════════════════════════════════════════

/// لون كل خط (بترتيب الاختيار، ≤ [kCompareMax]): لوحة الرسوم + أدوار الثيم
List<Color> compareSeriesColors(AppColorTokens c) =>
    [c.accent, c.chart.indicator1, c.forecast, c.chart.indicator2, c.up, c.chart.indicator3];

/// نمط كل خط (متصل، متقطّع، منقّط…) حتى ينفرقوا بلا لون
const List<List<double>?> kCompareSeriesDashes = [
  null,
  [AppSpacing.xs, AppSpacing.xxs],
  [AppSpacing.xxs, AppSpacing.xxs],
  [AppSpacing.md, AppSpacing.xxs],
  [AppSpacing.xs, AppSpacing.xxs, AppSpacing.xxs, AppSpacing.xxs],
  [AppSpacing.xxs, AppSpacing.xs],
];

/// نص الخطأ الهادي للمقارنة
String compareErrorText(AppLocalizations l10n, Object error) {
  if (error is ApiException) {
    if (error.isOffline) return l10n.labOffline;
    final status = error.statusCode;
    if (status == 403 || status == 404) return l10n.labCompareNotFound;
    if (status == 409 || status == 422) return l10n.labCompareNotCompleted;
    if (status == 503) return l10n.labFeatureOff;
    if (error.kind == ApiErrorKind.rateLimited) return apiErrorText(l10n, error);
  }
  return l10n.labCompareError;
}

/// نص الخطأ الهادي لتصدير الـ CSV
String exportErrorText(AppLocalizations l10n, Object error) {
  if (error is ApiException) {
    if (error.isOffline) return l10n.labExportOffline;
    final status = error.statusCode;
    if (status == 403 || status == 404) return l10n.labExportNotFound;
    if (status == 503) return l10n.labFeatureOff;
    if (error.kind == ApiErrorKind.rateLimited) return apiErrorText(l10n, error);
  }
  return l10n.labExportFailed;
}

/// اسم الاختبار بالمقارنة (نفس اسم القائمة)
String compareRunName(AppLocalizations l10n, WidgetRef ref, BacktestRun run) => runStrategyName(l10n, ref, run);

/// الإعدادات: "سريع 9 · بطيء 21" (عناويننا لما معروفة، أرقام لاتينية)
String compareRunSettings(AppLocalizations l10n, WidgetRef ref, BacktestRun run) {
  final info = ref.watch(strategyCatalogProvider).valueOrNull?.byKey(run.strategyKey);
  final parts = info == null
      ? [for (final e in run.params.entries) '${e.key} ${Formatters.trimZeros(e.value.toStringAsFixed(2))}']
      : [
          for (final spec in info.params)
            if (run.params[spec.name] case final v?) '${paramLabel(l10n, run.strategyKey, spec)} ${spec.format(v)}',
        ];
  return parts.isEmpty ? '—' : UnitText.join(parts);
}

/// الفترة: "1h · 21/10/2026 – 21/12/2026" (توقيت الجهاز، أرقام لاتينية)
String compareRunPeriod(BuildContext context, BacktestRun run) {
  final loc = MaterialLocalizations.of(context);
  String date(DateTime t) => westernDigits(loc.formatShortDate(t.toLocal()));
  return UnitText.join([
    if (run.timeframe case final tf?) tf.label,
    if ((run.start, run.end) case (final s?, final e?)) '${date(s)} – ${date(e)}',
  ]);
}

/// علامة اللون + النمط (الأسطورة ورأس العمود)
class CompareSwatch extends StatelessWidget {
  const CompareSwatch({super.key, required this.index});

  final int index;

  @override
  Widget build(BuildContext context) {
    final colors = compareSeriesColors(context.colors);
    return ExcludeSemantics(
      child: CustomPaint(
        size: const Size(AppSpacing.lg, AppSizes.iconSm),
        painter: _SwatchPainter(colors[index % colors.length], kCompareSeriesDashes[index % kCompareSeriesDashes.length]),
      ),
    );
  }
}

class _SwatchPainter extends CustomPainter {
  _SwatchPainter(this.color, this.dash);

  final Color color;
  final List<double>? dash;

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = color
      ..strokeWidth = AppSizes.hairline * 3
      ..strokeCap = StrokeCap.round;
    final y = size.height / 2;
    final pattern = dash;
    if (pattern == null) {
      canvas.drawLine(Offset(0, y), Offset(size.width, y), paint);
      return;
    }
    var x = 0.0;
    var i = 0;
    while (x < size.width) {
      final len = pattern[i % pattern.length];
      if (i.isEven) canvas.drawLine(Offset(x, y), Offset((x + len).clamp(0, size.width), y), paint);
      x += len;
      i++;
    }
  }

  @override
  bool shouldRepaint(_SwatchPainter old) => old.color != color || old.dash != dash;
}

/// رسم رأس المال المطبّع (100 بالبداية): خط لكل اختبار + أسطورة
class CompareEquityChart extends ConsumerWidget {
  const CompareEquityChart({super.key, required this.runs});

  final List<BacktestRun> runs;

  /// ارتفاع منطقة الرسم (مع المحاور)
  static const double height = AppSpacing.huge * 5;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final colors = compareSeriesColors(c);
    final axisStyle = context.type.numSmall;
    final scaler = MediaQuery.textScalerOf(context);
    final names = [for (final r in runs) compareRunName(l10n, ref, r)];
    final lines = [
      for (var i = 0; i < runs.length; i++)
        if (runs[i].equity.isNotEmpty) l10n.labCompareLineSpoken(names[i], Formatters.trimZeros(runs[i].equity.last.value.toStringAsFixed(1))),
    ];

    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(header: true, child: Text(l10n.labCompareChartTitle, style: context.textTheme.titleSmall)),
          Text(l10n.labCompareChartHint, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
          const SizedBox(height: AppSpacing.sm),
          Semantics(
            container: true,
            label: l10n.labCompareChartSpoken('${runs.length}', lines.join('. ')),
            excludeSemantics: true,
            child: Directionality(
              textDirection: TextDirection.ltr,
              child: SizedBox(
                height: scaler.scale(height),
                child: SfCartesianChart(
                  plotAreaBorderWidth: 0,
                  margin: EdgeInsets.zero,
                  primaryXAxis: DateTimeAxis(
                    desiredIntervals: 3,
                    majorGridLines: const MajorGridLines(width: 0),
                    majorTickLines: const MajorTickLines(size: 0),
                    axisLine: AxisLine(width: AppSizes.hairline, color: c.chart.grid),
                    labelIntersectAction: AxisLabelIntersectAction.hide,
                    edgeLabelPlacement: EdgeLabelPlacement.shift,
                    axisLabelFormatter: (details) => ChartAxisLabel(
                      calendarShortDate(context, DateTime.fromMillisecondsSinceEpoch(details.value.toInt()).toLocal()),
                      axisStyle,
                    ),
                  ),
                  primaryYAxis: NumericAxis(
                    opposedPosition: true,
                    rangePadding: ChartRangePadding.additional,
                    desiredIntervals: 4,
                    majorGridLines: MajorGridLines(width: AppSizes.hairline, color: c.chart.grid),
                    majorTickLines: const MajorTickLines(size: 0),
                    axisLine: const AxisLine(width: 0),
                    axisLabelFormatter: (details) =>
                        ChartAxisLabel(Formatters.trimZeros(details.value.toStringAsFixed(1)), axisStyle),
                  ),
                  series: [
                    for (var i = 0; i < runs.length; i++)
                      LineSeries<EquityPoint, DateTime>(
                        name: names[i],
                        dataSource: runs[i].equity,
                        xValueMapper: (p, _) => p.time,
                        yValueMapper: (p, _) => p.value,
                        color: colors[i % colors.length],
                        width: AppSizes.hairline * 2,
                        dashArray: kCompareSeriesDashes[i % kCompareSeriesDashes.length],
                        animationDuration: context.reduceMotion ? 0 : AppMotion.page.inMilliseconds.toDouble(),
                      ),
                  ],
                ),
              ),
            ),
          ),
          const SizedBox(height: AppSpacing.sm),
          // الأسطورة: علامة + اسم (بيلتف، الاسم الطويل بيتقصّ)
          ExcludeSemantics(
            child: Wrap(
              spacing: AppSpacing.md,
              runSpacing: AppSpacing.xs,
              children: [
                for (var i = 0; i < runs.length; i++)
                  ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: AppSpacing.huge * 4),
                    child: Row(
                      mainAxisSize: MainAxisSize.min,
                      children: [
                        CompareSwatch(index: i),
                        const SizedBox(width: AppSpacing.xs),
                        Flexible(
                          child: Text(names[i], maxLines: 1, overflow: TextOverflow.ellipsis, style: context.textTheme.bodySmall),
                        ),
                      ],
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

/// جدول الأرقام: صف لكل مقياس، عمود لكل اختبار. الأحسن بالصف = خلفية من الثيم
/// + نجمة + خط عريض (مش بس اللون). بيتمرّر أفقيًا (وبالعربي من اليمين).
class CompareMetricsTable extends ConsumerWidget {
  const CompareMetricsTable({super.key, required this.runs});

  final List<BacktestRun> runs;

  /// عرض عمود الاختبار وعمود العناوين
  static const double columnWidth = AppSpacing.huge * 3;

  String? _value(AppLocalizations l10n, CompareMetric metric, BacktestRun run) {
    final m = run.metrics;
    if (m == null) return null;
    final u = UnitText(l10n);
    return switch (metric) {
      CompareMetric.totalReturn => m.totalReturnPct == null ? null : u.signedPercent(m.totalReturnPct!),
      CompareMetric.maxDrawdown => m.maxDrawdownPct == null ? null : u.signedPercent(-m.maxDrawdownPct!.abs()),
      CompareMetric.winRate => m.winRatePct == null ? null : u.percentText('${m.winRatePct!.toStringAsFixed(1)}%'),
      CompareMetric.profitFactor => m.profitFactor?.toStringAsFixed(2),
      CompareMetric.averageTrade => switch ((m.averageTrade, run.moneyCurrency)) {
          (final v?, final cur?) => u.moneyCode(v, cur, signed: true),
          _ => null,
        },
      CompareMetric.trades => m.trades == null ? null : '${m.trades}',
    };
  }

  static String _label(AppLocalizations l10n, CompareMetric metric) => switch (metric) {
        CompareMetric.totalReturn => l10n.labStatReturn,
        CompareMetric.maxDrawdown => l10n.labStatDrawdown,
        CompareMetric.winRate => l10n.labStatWinRate,
        CompareMetric.profitFactor => l10n.labStatProfitFactor,
        CompareMetric.averageTrade => l10n.labStatAvgTrade,
        CompareMetric.trades => l10n.labStatTrades,
      };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final text = context.textTheme;
    final names = [for (final r in runs) compareRunName(l10n, ref, r)];
    final metrics = [
      for (final metric in CompareMetric.values)
        if (runs.any((r) => _value(l10n, metric, r) != null)) metric,
    ];

    Widget cell(Widget child, {Color? color}) => Container(
          color: color,
          padding: const EdgeInsets.symmetric(horizontal: AppSpacing.sm, vertical: AppSpacing.xs),
          alignment: AlignmentDirectional.centerStart,
          child: child,
        );

    Widget label(String value) => cell(Text(value, style: text.bodySmall!.copyWith(color: c.fg2)));

    TableRow textRow(String title, List<String> values) => TableRow(
          children: [
            label(title),
            for (var i = 0; i < runs.length; i++)
              Semantics(
                label: '$title, ${names[i]}: ${stripBidiIsolates(values[i])}',
                excludeSemantics: true,
                child: cell(Text(values[i], maxLines: 3, overflow: TextOverflow.ellipsis, style: text.bodySmall)),
              ),
          ],
        );

    final rows = <TableRow>[
      // رأس الجدول: العلامة + الاسم (بيتقصّ)
      TableRow(
        decoration: BoxDecoration(color: c.inset),
        children: [
          cell(Text(l10n.labCompareStrategy, style: text.labelMedium!.copyWith(color: c.fg2))),
          for (var i = 0; i < runs.length; i++)
            Semantics(
              header: true,
              label: names[i],
              excludeSemantics: true,
              child: cell(Row(
                children: [
                  CompareSwatch(index: i),
                  const SizedBox(width: AppSpacing.xs),
                  Expanded(
                    child: Text(names[i], maxLines: 2, overflow: TextOverflow.ellipsis, style: text.labelMedium),
                  ),
                ],
              )),
            ),
        ],
      ),
      textRow(l10n.labCompareSettings, [for (final r in runs) compareRunSettings(l10n, ref, r)]),
      textRow(l10n.labComparePeriod, [for (final r in runs) compareRunPeriod(context, r)]),
      for (final metric in metrics) _metricRow(context, l10n, metric, names, cell, label),
    ];

    return AppCard(
      padding: EdgeInsets.zero,
      child: ClipRRect(
        borderRadius: AppRadii.card,
        child: SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Table(
            defaultColumnWidth: const FixedColumnWidth(columnWidth),
            defaultVerticalAlignment: TableCellVerticalAlignment.intrinsicHeight,
            border: TableBorder(horizontalInside: BorderSide(color: c.hairline, width: AppSizes.hairline)),
            children: rows,
          ),
        ),
      ),
    );
  }

  TableRow _metricRow(
    BuildContext context,
    AppLocalizations l10n,
    CompareMetric metric,
    List<String> names,
    Widget Function(Widget child, {Color? color}) cell,
    Widget Function(String value) label,
  ) {
    final c = context.colors;
    final best = bestOf(metric, runs);
    final title = _label(l10n, metric);
    return TableRow(
      children: [
        label(title),
        for (var i = 0; i < runs.length; i++)
          () {
            final value = _value(l10n, metric, runs[i]);
            final isBest = best.contains(i);
            final shown = value ?? '—';
            return Semantics(
              label: [
                '$title, ${names[i]}: ${stripBidiIsolates(shown)}',
                if (isBest) l10n.labCompareBest,
              ].join(', '),
              excludeSemantics: true,
              child: cell(
                Row(
                  children: [
                    Flexible(
                      child: Text(
                        shown,
                        style: context.type.numSmall.copyWith(
                          color: c.fg,
                          fontWeight: isBest ? FontWeight.w700 : null,
                        ),
                      ),
                    ),
                    if (isBest) ...[
                      const SizedBox(width: AppSpacing.xxs),
                      Icon(Icons.star_rounded, size: AppSizes.iconSm, color: c.accent),
                    ],
                  ],
                ),
                color: isBest ? c.accentSoft : null,
              ),
            );
          }(),
      ],
    );
  }
}
