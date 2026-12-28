import 'package:flutter/material.dart';

import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../l10n/app_localizations.dart';
import '../../calendar/widgets/calendar_labels.dart';
import '../../strategy_lab/widgets/strategy_lab_widgets.dart' show EquityPainter;
import '../models/volatility_models.dart';
import 'volatility_parts.dart';

/// نقاط الرسم: المدى الوسيط بالدولار لكل يوم محمّل، الأقدم أول
List<({DateTime time, double value})> volatilityChartPoints(Iterable<VolatilityDay> days) {
  final points = [
    for (final d in days)
      if (d.medianUsd case final usd?) (time: d.day, value: usd),
  ]..sort((a, b) => a.time.compareTo(b.time));
  return points;
}

/// رسم صغير: المدى الوسيط (p50 بالدولار) مقابل اليوم - نفس رسّام منحنى التقويم
/// ومختبر الاستراتيجيات (خط محايد + الأعلى والأدنى معلّمين). بيطلع بس مع
/// [minPoints] أيام أو أكتر. محور الوقت من اليسار لليمين دايمًا.
class VolatilityHistoryChart extends StatelessWidget {
  const VolatilityHistoryChart({super.key, required this.points});

  final List<({DateTime time, double value})> points;

  static const int minPoints = 3;

  static const double plotHeight = AppSpacing.huge * 2;

  static bool visible(List<({DateTime time, double value})> points) => points.length >= minPoints;

  @override
  Widget build(BuildContext context) {
    if (!visible(points)) return const SizedBox.shrink();
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final small = context.textTheme.labelSmall!.copyWith(color: c.fg2);
    final markStyle = small.copyWith(color: c.fg);
    final scaler = MediaQuery.textScalerOf(context);
    final band = scaler.scale(markStyle.fontSize!) * (markStyle.height ?? 1) + AppSpacing.xxs * 2;
    final dir = Directionality.of(context);
    var low = points.first.value, high = points.first.value;
    for (final p in points) {
      if (p.value < low) low = p.value;
      if (p.value > high) high = p.value;
    }
    String when(DateTime day) => calendarShortDate(context, volDisplayDay(day));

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
          const SizedBox(height: AppSpacing.xs),
          Directionality(
            textDirection: TextDirection.ltr,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                SizedBox(
                  height: plotHeight + band * 2,
                  child: CustomPaint(
                    painter: EquityPainter(
                      points: points,
                      line: c.forecast,
                      fill: c.forecastSoft,
                      grid: c.chart.grid,
                      band: band,
                      highLabel: high == low ? null : l10n.volChartHigh(volAmount(unit, high)),
                      lowLabel: high == low ? null : l10n.volChartLow(volAmount(unit, low)),
                      labelStyle: markStyle,
                      textScaler: scaler,
                      textDirection: dir,
                    ),
                  ),
                ),
                Row(
                  children: [
                    Expanded(child: Text(when(points.first.time), style: small, textDirection: dir)),
                    Expanded(
                      child: Text(when(points.last.time), style: small, textDirection: dir, textAlign: TextAlign.right),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
