import 'package:flutter/material.dart';
import 'package:syncfusion_flutter_charts/charts.dart';

import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../models/volatility_models.dart';
import 'volatility_parts.dart';

/// نقطة بالرسم: يوم التداول (تاريخ محلي بنفس السنة / الشهر / اليوم) + المدى الوسيط
typedef VolatilityPoint = ({DateTime time, double value});

/// نقاط الرسم: المدى الوسيط بالدولار لكل يوم محمّل، الأقدم أول
List<VolatilityPoint> volatilityChartPoints(Iterable<VolatilityDay> days) {
  final points = [
    for (final d in days)
      if (d.medianUsd case final usd?) (time: volDisplayDay(d.day), value: usd),
  ]..sort((a, b) => a.time.compareTo(b.time));
  return points;
}

/// رسم المدى الوسيط (p50 بالدولار) مقابل اليوم: نفس Syncfusion ونفس قراءة
/// الضغط تبع رسم السعر (TrackballBehavior + مربع قراءة)، بس بضغطة / سحب.
/// تواريخ قليلة عالمحور الأفقي، كل الأرقام لاتينية. المحور من اليسار دايمًا.
/// بيطلع بس مع [minPoints] أيام أو أكتر.
class VolatilityHistoryChart extends StatelessWidget {
  const VolatilityHistoryChart({super.key, required this.points});

  final List<VolatilityPoint> points;

  static const int minPoints = 3;

  /// ارتفاع منطقة الرسم (مع المحاور)
  static const double height = AppSpacing.huge * 4;

  static bool visible(List<VolatilityPoint> points) => points.length >= minPoints;

  /// تسمية تاريخ عالمحور الأفقي ("Oct 21" / "21 أكتوبر")، أرقام لاتينية دايمًا
  static String dateLabel(BuildContext context, DateTime day) => calendarShortDate(context, day);

  /// تسمية قيمة عالمحور الرأسي، أرقام لاتينية دايمًا
  static String valueLabel(num value) => Formatters.grouped(value.toDouble());

  @override
  Widget build(BuildContext context) {
    if (!visible(points)) return const SizedBox.shrink();
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final axisStyle = context.type.numSmall;
    final scaler = MediaQuery.textScalerOf(context);
    final dir = Directionality.of(context);

    return Semantics(
      container: true,
      label: stripBidiIsolates(l10n.volChartSpoken(
        first: volAmount(unit, points.first.value),
        last: volAmount(unit, points.last.value),
        count: '${points.length}',
      )),
      excludeSemantics: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(l10n.volChartTitle, style: context.textTheme.titleSmall),
          Text(l10n.volChartHint, style: context.textTheme.bodySmall!.copyWith(color: c.fg2)),
          const SizedBox(height: AppSpacing.xs),
          Directionality(
            textDirection: TextDirection.ltr,
            child: SizedBox(
              height: scaler.scale(height),
              child: SfCartesianChart(
                plotAreaBorderWidth: 0,
                margin: EdgeInsets.zero,
                primaryXAxis: DateTimeAxis(
                  intervalType: DateTimeIntervalType.days,
                  desiredIntervals: 3,
                  majorGridLines: const MajorGridLines(width: 0),
                  majorTickLines: const MajorTickLines(size: 0),
                  axisLine: AxisLine(width: AppSizes.hairline, color: c.chart.grid),
                  labelIntersectAction: AxisLabelIntersectAction.hide,
                  edgeLabelPlacement: EdgeLabelPlacement.shift,
                  axisLabelFormatter: (details) => ChartAxisLabel(
                    dateLabel(context, DateTime.fromMillisecondsSinceEpoch(details.value.toInt())),
                    axisStyle,
                  ),
                ),
                primaryYAxis: NumericAxis(
                  opposedPosition: true,
                  rangePadding: ChartRangePadding.additional,
                  desiredIntervals: 3,
                  majorGridLines: MajorGridLines(width: AppSizes.hairline, color: c.chart.grid),
                  majorTickLines: const MajorTickLines(size: 0),
                  axisLine: const AxisLine(width: 0),
                  axisLabelFormatter: (details) => ChartAxisLabel(valueLabel(details.value), axisStyle),
                ),
                trackballBehavior: TrackballBehavior(
                  enable: true,
                  activationMode: ActivationMode.singleTap,
                  tooltipDisplayMode: TrackballDisplayMode.nearestPoint,
                  lineColor: c.chart.crosshair,
                  lineDashArray: const [AppSpacing.xxs, AppSpacing.xxs],
                  markerSettings: TrackballMarkerSettings(
                    markerVisibility: TrackballVisibilityMode.visible,
                    color: c.forecast,
                    borderColor: c.card,
                  ),
                  builder: (context, details) {
                    final x = details.groupingModeInfo?.points.firstOrNull?.x ?? details.point?.x;
                    final index = x is DateTime
                        ? points.indexWhere((p) => p.time == x)
                        : (details.pointIndex ?? -1);
                    if (index < 0 || index >= points.length) return const SizedBox.shrink();
                    return VolatilityChartReadout(point: points[index], textDirection: dir);
                  },
                ),
                series: [
                  AreaSeries<VolatilityPoint, DateTime>(
                    dataSource: points,
                    xValueMapper: (p, _) => p.time,
                    yValueMapper: (p, _) => p.value,
                    color: c.forecastSoft,
                    borderColor: c.forecast,
                    borderWidth: AppSizes.hairline * 2,
                    animationDuration: context.reduceMotion ? 0 : AppMotion.page.inMilliseconds.toDouble(),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// مربع القراءة (ضغطة / سحب): التاريخ + "≈ 37 دولار" - نفس شكل قراءة الشمعة
class VolatilityChartReadout extends StatelessWidget {
  const VolatilityChartReadout({super.key, required this.point, required this.textDirection});

  final VolatilityPoint point;

  /// لغة التطبيق (الرسم نفسه LTR)
  final TextDirection textDirection;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final unit = UnitText(AppLocalizations.of(context)!);
    return Directionality(
      textDirection: textDirection,
      child: DecoratedBox(
        decoration: BoxDecoration(
          color: c.raised,
          borderRadius: AppRadii.card,
          border: Border.all(color: c.lineStrong),
        ),
        child: Padding(
          padding: const EdgeInsets.all(AppSpacing.xs),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(calendarShortDate(context, point.time), style: context.textTheme.labelSmall),
              VolPhraseText(
                volApproxAmount(unit, point.value),
                numberStyle: context.type.numSmall.copyWith(color: c.fg),
                textStyle: context.textTheme.labelSmall!.copyWith(color: c.fg),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
