import 'package:flutter/material.dart';

import '../../../core/format/formatters.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/direction_badge.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/models/instrument_catalog.dart';
import '../models/chart_analysis.dart';

// ═══════════════════════════════════════════════════════════
// R7b: قطع مشتركة لنتيجة تحليل الصورة (كرت المحادثة + شاشة النتيجة).
// الاتجاه / الفكرة دايمًا أيقونة + كلمة (مش اللون لحالو)؛ بنفسجي = ناتج نموذج.
// ═══════════════════════════════════════════════════════════

/// كلمة الفكرة: buy → Long، sell → Short، wait → Wait (أبدًا "اشترِ")
String chartActionLabel(AppLocalizations l10n, ChartAction action) => switch (action) {
      ChartAction.buy => l10n.directionLong,
      ChartAction.sell => l10n.directionShort,
      ChartAction.wait => l10n.chartActionWait,
    };

/// R7b2: اسم الشكل الفني (`patterns[].name`، نص حر من النموذج). الأمثلة
/// الموثّقة (docs/chart-analysis.md + تعليمات النموذج chart_v5: double top،
/// ascending triangle، head and shoulders، flag، range) + عكسها المباشر
/// بتنترجم. غير هيك = كما هو بأول حرف كبير، وما بينشال أبدًا.
String chartPatternLabel(AppLocalizations l10n, String raw) {
  final key = raw.toLowerCase().replaceAll(RegExp(r'[_\-]+'), ' ').replaceAll(RegExp(r'\s+'), ' ').trim();
  final known = switch (key) {
    'range' || 'trading range' || 'sideways range' => l10n.chartPatternRange,
    'double top' => l10n.chartPatternDoubleTop,
    'double bottom' => l10n.chartPatternDoubleBottom,
    'ascending triangle' => l10n.chartPatternAscendingTriangle,
    'descending triangle' => l10n.chartPatternDescendingTriangle,
    'head and shoulders' || 'head & shoulders' => l10n.chartPatternHeadShoulders,
    'inverse head and shoulders' || 'inverse head & shoulders' => l10n.chartPatternInverseHeadShoulders,
    'flag' => l10n.chartPatternFlag,
    _ => null,
  };
  if (known != null) return known;
  final text = raw.replaceAll('_', ' ').trim();
  if (text.isEmpty) return raw;
  return text[0].toUpperCase() + text.substring(1);
}

String chartTrendLabel(AppLocalizations l10n, ChartTrend trend) => switch (trend) {
      ChartTrend.up => l10n.chartTrendRising,
      ChartTrend.down => l10n.chartTrendFalling,
      ChartTrend.sideways => l10n.chartTrendSideways,
    };

IconData chartTrendIcon(ChartTrend trend) => switch (trend) {
      ChartTrend.up => Icons.trending_up_rounded,
      ChartTrend.down => Icons.trending_down_rounded,
      ChartTrend.sideways => Icons.trending_flat_rounded,
    };

/// "Uptrend, strength 70%"
String chartTrendText(AppLocalizations l10n, ChartTrend trend, double? strength) => [
      chartTrendLabel(l10n, trend),
      if (strength != null) l10n.chartTrendStrength(Formatters.percent(strength)),
    ].join(', ');

/// دقة الأسعار: من الكتالوج إذا الرمز معروف (gold 2، JPY 3، الباقي 5)، وإلا
/// الرقم كما هو بلا أصفار زيادة
String chartPrice(double value, String? symbol) {
  final precision = symbol == null ? null : catalogInstrument(_normalizedSymbol(symbol) ?? symbol)?.precision;
  if (precision != null) return value.toStringAsFixed(precision);
  return Formatters.trimZeros(value.toStringAsFixed(value >= 100 ? 2 : 5));
}

/// "XAUUSD" / "OANDA:XAUUSD" / "GOLD" → [kGoldSymbol] (للدقة بس)
String? _normalizedSymbol(String raw) {
  final letters = raw.toUpperCase().split(':').last.replaceAll(RegExp('[^A-Z]'), '');
  if (letters.startsWith('GOLD')) return kGoldSymbol;
  if (letters.length < 6) return null;
  return '${letters.substring(0, 3)}/${letters.substring(3, 6)}';
}

/// شارة الفكرة: Long / Short (نفس شارة الاتجاه) أو "Wait" (أيقونة إيقاف مؤقت)
class ChartBiasBadge extends StatelessWidget {
  const ChartBiasBadge(this.action, {super.key});

  final ChartAction action;

  @override
  Widget build(BuildContext context) {
    if (action == ChartAction.buy) return const DirectionBadge(SignalDirection.long);
    if (action == ChartAction.sell) return const DirectionBadge(SignalDirection.short);
    final c = context.colors;
    return DecoratedBox(
      decoration: BoxDecoration(color: c.selected, borderRadius: AppRadii.badge),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs / 2),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.pause_rounded, size: AppSizes.iconSm - 2, color: c.fg2),
            const SizedBox(width: AppSpacing.xxs),
            Text(AppLocalizations.of(context)!.chartActionWait, style: context.textTheme.labelSmall!.copyWith(color: c.fg2)),
          ],
        ),
      ),
    );
  }
}

/// الاتجاه: أيقونة + كلمة (+ القوة)
class ChartTrendText extends StatelessWidget {
  const ChartTrendText({super.key, required this.trend, this.strength});

  final ChartTrend trend;
  final double? strength;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Icon(chartTrendIcon(trend), size: AppSizes.iconSm, color: c.fg2),
        const SizedBox(width: AppSpacing.xxs),
        Flexible(child: Text(chartTrendText(l10n, trend, strength), style: context.textTheme.labelMedium)),
      ],
    );
  }
}

/// "XAU/USD · 15m" من الصورة (null = ولا واحد بيّن)
String? chartInstrumentLine(ChartAnalysisResult result) {
  final parts = [
    if (result.symbol case final s?) s,
    if (result.timeframe case final t?) t,
  ];
  return parts.isEmpty ? null : parts.join(' · ');
}
