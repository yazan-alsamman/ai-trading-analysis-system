import 'package:flutter/material.dart';

import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../l10n/app_localizations.dart';
import '../../strategy_lab/widgets/strategy_lab_widgets.dart' show EquityPainter;
import 'calendar_labels.dart';

/// رسم صغير للقيم الفعلية المحلّلة (نفس رسّام منحنى رأس المال بمختبر
/// الاستراتيجيات: خط محايد + الأعلى والأدنى معلّمين). بيطلع بس مع [minPoints]
/// أرقام أو أكتر. محور الوقت من اليسار لليمين دايمًا (متل باقي الرسوم).
class ReleaseChart extends StatelessWidget {
  const ReleaseChart({super.key, required this.points});

  final List<({DateTime time, double value})> points;

  static const int minPoints = 3;

  /// ارتفاع الخط نفسه (فوق وتحت مساحة التسميات)
  static const double plotHeight = AppSpacing.huge * 2;

  static String value(double v) => Formatters.grouped(v, decimals: 4);

  @override
  Widget build(BuildContext context) {
    if (points.length < minPoints) return const SizedBox.shrink();
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final unit = UnitText(l10n);
    final small = context.textTheme.labelSmall!.copyWith(color: c.fg2);
    final markStyle = small.copyWith(color: c.fg);
    final scaler = MediaQuery.textScalerOf(context);
    // مساحة فوق / تحت الخط لتسمية الأعلى / الأدنى (سطر نص بحجم الخط الحالي)
    final band = scaler.scale(markStyle.fontSize!) * (markStyle.height ?? 1) + AppSpacing.xxs * 2;
    final dir = Directionality.of(context);
    var low = points.first.value, high = points.first.value;
    for (final p in points) {
      if (p.value < low) low = p.value;
      if (p.value > high) high = p.value;
    }
    String when(DateTime t) => calendarShortDate(context, t.toLocal());

    return Semantics(
      container: true,
      label: l10n.calChartSpoken(first: value(points.first.value), last: value(points.last.value), count: '${points.length}'),
      excludeSemantics: true,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(l10n.calChartTitle, style: context.textTheme.titleSmall),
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
                      line: c.fg,
                      fill: c.fg.withValues(alpha: 0.08),
                      grid: c.chart.grid,
                      band: band,
                      highLabel: high == low ? null : l10n.calChartHigh(unit.iso(value(high))),
                      lowLabel: high == low ? null : l10n.calChartLow(unit.iso(value(low))),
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

/// للاختبارات: نفس شرط الظهور
bool releaseChartVisible(List<({DateTime time, double value})> points) => points.length >= ReleaseChart.minPoints;

