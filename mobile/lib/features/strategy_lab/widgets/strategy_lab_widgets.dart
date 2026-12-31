import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/western_digits.dart';
import '../../../core/format/formatters.dart';
import '../../../core/format/unit_text.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/app_button.dart';
import '../../../core/widgets/app_card.dart';
import '../../../core/widgets/feedback_states.dart';
import '../../../core/widgets/headings.dart';
import '../../../core/widgets/stat_tiles.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/data/market_status.dart';
import '../models/strategy_lab_models.dart';
import '../view_models/strategy_lab_providers.dart';
import 'strategy_lab_text.dart';

// R7c: قطع المختبر المشتركة (كرت تبويب Signals + شاشة المختبر + شاشة النتيجة).
// ألوان محايدة / البراند (مش بنفسجي الـ AI): صعود / هبوط بس للاتجاه مع كلمة وسهم.

/// "Rule-based · not AI" (شارة صغيرة محايدة)
class RuleBasedTag extends StatelessWidget {
  const RuleBasedTag({super.key});

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    return DecoratedBox(
      decoration: BoxDecoration(color: c.inset, borderRadius: BorderRadius.circular(AppRadii.pill)),
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: AppSpacing.xs, vertical: AppSpacing.xxs),
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            ExcludeSemantics(child: Icon(Icons.rule_rounded, size: AppSizes.iconSm, color: c.fg2)),
            const SizedBox(width: AppSpacing.xxs),
            Flexible(child: Text(AppLocalizations.of(context)!.labRuleBased, style: context.textTheme.labelSmall!.copyWith(color: c.fg2))),
          ],
        ),
      ),
    );
  }
}

class LabSectionTitle extends StatelessWidget {
  const LabSectionTitle(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(bottom: AppSpacing.xs),
        child: Semantics(header: true, child: Eyebrow(text)),
      );
}

/// R7c2: صف شرائح واحد (الإطار، الفترة): بيتمرّر أفقيًا إذا ما وسع (خط كبير /
/// شاشة صغيرة)، فولا شريحة بتنزل لحالها لسطر تاني
class LabChipRow extends StatelessWidget {
  const LabChipRow({super.key, required this.label, required this.children});

  final String label;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Semantics(
        label: label,
        container: true,
        child: SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          child: Row(
            children: [
              for (var i = 0; i < children.length; i++) ...[
                if (i > 0) const SizedBox(width: AppSpacing.xs),
                children[i],
              ],
            ],
          ),
        ),
      );
}

/// سطر الإشارة الحالية (عقدة وحدة للقارئ الصوتي): Buy / Sell / No signal + الوقت
/// + السبب، وسطر "السوق مغلق" إذا مغلق. [title] = اسم الاستراتيجية (بالكرت).
class StrategySignalSummary extends ConsumerWidget {
  const StrategySignalSummary({super.key, required this.query, required this.symbol, this.title});

  final StrategySignalQuery query;
  final String symbol;
  final String? title;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final signal = ref.watch(strategySignalProvider(query));
    final closed = ref.watch(marketStatusProvider(symbol))?.isClosed ?? false;

    return signal.when(
      skipLoadingOnRefresh: false,
      loading: () => const LoadingRegion(child: Skeleton(height: AppSpacing.huge, radius: AppRadii.card)),
      // R7c2: الـ preview فشل / مش متاح = ولا شي (الشاشة والكرت بيخفّوا القسم
      // كلو؛ السحب للتحديث بيرجع يسأل). "No signal" من الخادم = بيانات حقيقية تحت.
      error: (_, __) => const SizedBox.shrink(),
      data: (s) {
        final side = s.side;
        final color = switch (side) {
          StrategySide.buy => c.up,
          StrategySide.sell => c.down,
          null => c.fg2,
        };
        final icon = switch (side) {
          StrategySide.buy => Icons.north_east_rounded,
          StrategySide.sell => Icons.south_east_rounded,
          null => Icons.remove_rounded,
        };
        final lastBar = s.lastBarTime;
        final detail = side != null && lastBar != null
            ? l10n.labSignalOnCandle(labDateTime(context, lastBar))
            : l10n.labSignalNoneDetail;
        final reason = side != null ? signalReasonText(l10n, s.latest?.reason) : null;
        final latest = s.latest;
        final last = side == null && latest != null ? l10n.labLastSignal(sideWord(l10n, latest.side), labDateTime(context, latest.time)) : null;
        final spoken = [
          if (title != null) title!,
          '${l10n.labCurrentSignal}: ${sideWord(l10n, side)}',
          detail,
          if (reason != null) reason,
          if (last != null) last,
          if (closed) l10n.labMarketClosedBasis,
        ].join('. ');

        return Semantics(
          container: true,
          label: spoken,
          excludeSemantics: true,
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(icon, size: AppSizes.iconLg, color: color),
                  const SizedBox(width: AppSpacing.xs),
                  Flexible(child: Text(sideWord(l10n, side), style: context.textTheme.titleMedium!.copyWith(color: color))),
                ],
              ),
              const SizedBox(height: AppSpacing.xxs),
              Text(detail, style: context.textTheme.bodySmall),
              if (reason != null) Text(reason, style: context.textTheme.bodySmall),
              if (last != null) Text(last, style: context.textTheme.bodySmall),
              if (closed) ...[
                const SizedBox(height: AppSpacing.xxs),
                Text(l10n.labMarketClosedBasis, style: context.textTheme.labelSmall!.copyWith(color: c.fg3)),
              ],
            ],
          ),
        );
      },
    );
  }
}

/// أرقام الاختبار (يلي بعتها الخادم بس؛ الناقص مخفي). [max] = كم مربع (الكرت 3).
/// [currency] = عملة المبالغ ([BacktestRun.moneyCurrency])؛ null = "المتوسط لكل
/// صفقة" مخفي (R7c2: ولا رقم بلا معنى واضح).
List<StatTileData> backtestStatTiles(BuildContext context, BacktestMetrics m, {int? max, String? currency}) {
  final l10n = AppLocalizations.of(context)!;
  final c = context.colors;
  // R9b: القيم معزولة (الإشارة ما بتنقلب)؛ المنطوق بلا عزل
  final u = UnitText(l10n);
  Color? signColor(double v) => v > 0 ? c.up : (v < 0 ? c.down : null);
  final tiles = [
    if (m.totalReturnPct case final v?)
      StatTileData(
        icon: Icons.trending_up_rounded,
        value: u.signedPercent(v),
        label: l10n.labStatReturn,
        spoken: l10n.labStatReturnSpoken(signedPercent(v)),
        valueColor: signColor(v),
      ),
    if (m.winRatePct case final v?)
      StatTileData(
        icon: Icons.percent_rounded,
        value: u.percentText('${v.toStringAsFixed(1)}%'),
        label: l10n.labStatWinRate,
        spoken: l10n.labStatWinRateSpoken('${v.toStringAsFixed(1)}%'),
      ),
    if (m.trades case final v?)
      StatTileData(icon: Icons.swap_vert_rounded, value: '$v', label: l10n.labStatTrades, spoken: l10n.labStatTradesSpoken('$v')),
    if ((m.averageTrade, currency) case (final v?, final unit?))
      StatTileData(
        icon: Icons.functions_rounded,
        value: u.moneyCode(v, unit, signed: true),
        label: l10n.labStatAvgTrade,
        spoken: stripBidiIsolates(l10n.labStatAvgTradeSpoken(u.money(v, unit, signed: true))),
        valueColor: signColor(v),
      ),
    if (m.maxDrawdownPct case final v?)
      StatTileData(
        icon: Icons.south_rounded,
        value: u.signedPercent(-v.abs()),
        label: l10n.labStatDrawdown,
        spoken: l10n.labStatDrawdownSpoken(signedPercent(-v.abs())),
      ),
    if (m.profitFactor case final v?)
      StatTileData(
        icon: Icons.balance_rounded,
        value: v.toStringAsFixed(2),
        label: l10n.labStatProfitFactor,
        spoken: l10n.labStatProfitFactorSpoken(v.toStringAsFixed(2)),
      ),
  ];
  return max == null ? tiles : tiles.take(max).toList();
}

/// منحنى رأس المال (CustomPaint، محايد) + ملخّص نصي للقارئ الصوتي. R7c2: قيمة
/// البداية والنهاية فوق، الأعلى والأدنى معلّمين بقيمهن على الخط، وتاريخ البداية
/// والنهاية تحت (توقيت الجهاز، لغة التطبيق). محور الوقت من اليسار لليمين دايمًا
/// (متل الرسم الرئيسي) حتى بالعربي.
class EquityCurve extends StatelessWidget {
  const EquityCurve({super.key, required this.points, this.height = 140});

  final List<EquityPoint> points;
  final double height;

  static ({EquityPoint low, EquityPoint high}) extremes(List<EquityPoint> points) {
    var low = points.first, high = points.first;
    for (final p in points) {
      if (p.value < low.value) low = p;
      if (p.value > high.value) high = p;
    }
    return (low: low, high: high);
  }

  static String value(double v) => Formatters.grouped(v, decimals: 2);

  static String spokenSummary(AppLocalizations l10n, MaterialLocalizations dates, List<EquityPoint> points) {
    final (:low, :high) = extremes(points);
    String day(DateTime t) => westernDigits(dates.formatShortMonthDay(t.toLocal()));
    return l10n.labEquitySpoken(
      start: value(points.first.value),
      startDate: day(points.first.time),
      end: value(points.last.value),
      endDate: day(points.last.time),
      low: value(low.value),
      lowDate: day(low.time),
      high: value(high.value),
      highDate: day(high.time),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    if (points.length < 2) return const SizedBox.shrink();
    final c = context.colors;
    final small = context.textTheme.labelSmall!.copyWith(color: c.fg2);
    final strong = context.textTheme.labelMedium!.copyWith(color: c.fg);
    final (:low, :high) = extremes(points);
    final markStyle = small.copyWith(color: c.fg);
    final scaler = MediaQuery.textScalerOf(context);
    // مساحة فوق / تحت الخط لاسم الأعلى / الأدنى
    final band = scaler.scale(markStyle.fontSize ?? 11) * (markStyle.height ?? 1.4) + AppSpacing.xxs * 2;
    // اتجاه النص تبع اللغة (عربي = RTL جوّا التسمية)؛ المحور نفسه LTR
    final dir = Directionality.of(context);
    // R9b: الرقم معزول جوّا "البداية 10,000" (الإشارة ما بتنقلب)
    String shown(double v) => UnitText(l10n).iso(value(v));

    return Semantics(
      container: true,
      label: '${l10n.labEquity}. ${spokenSummary(l10n, MaterialLocalizations.of(context), points)}',
      excludeSemantics: true,
      child: Directionality(
        textDirection: TextDirection.ltr,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _EdgeRow(
              start: Text(l10n.labEquityStart(shown(points.first.value)), style: strong, textDirection: dir),
              end: Text(l10n.labEquityEnd(shown(points.last.value)), style: strong, textDirection: dir, textAlign: TextAlign.right),
            ),
            SizedBox(
              height: height + band * 2,
              width: double.infinity,
              child: CustomPaint(
                painter: EquityPainter(
                  points: points,
                  line: c.fg,
                  fill: c.fg.withValues(alpha: 0.08),
                  grid: c.chart.grid,
                  band: band,
                  highLabel: high.value == low.value ? null : l10n.labEquityHigh(shown(high.value)),
                  lowLabel: high.value == low.value ? null : l10n.labEquityLow(shown(low.value)),
                  labelStyle: markStyle,
                  textScaler: scaler,
                  textDirection: dir,
                ),
              ),
            ),
            _EdgeRow(
              start: Text(labDate(context, points.first.time), style: small, textDirection: dir),
              end: Text(labDate(context, points.last.time), style: small, textDirection: dir, textAlign: TextAlign.right),
            ),
          ],
        ),
      ),
    );
  }
}

/// صف بطرفين (يسار / يمين)؛ الطويل بيلتفّ بدل ما يطلع برّا
class _EdgeRow extends StatelessWidget {
  const _EdgeRow({required this.start, required this.end});

  final Widget start;
  final Widget end;

  @override
  Widget build(BuildContext context) => Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(child: start),
          const SizedBox(width: AppSpacing.sm),
          Expanded(child: Align(alignment: Alignment.centerRight, child: end)),
        ],
      );
}

/// رسم المنحنى (عام للاختبارات: تسميات الأعلى / الأدنى)
class EquityPainter extends CustomPainter {
  EquityPainter({
    required this.points,
    required this.line,
    required this.fill,
    required this.grid,
    required this.band,
    required this.labelStyle,
    required this.textScaler,
    required this.textDirection,
    this.highLabel,
    this.lowLabel,
  });

  final List<EquityPoint> points;
  final Color line;
  final Color fill;
  final Color grid;

  /// مساحة النص فوق وتحت الخط
  final double band;
  final String? highLabel;
  final String? lowLabel;
  final TextStyle labelStyle;
  final TextScaler textScaler;

  /// لغة النص (عربي = RTL داخل التسمية)؛ المحور نفسه دايمًا من اليسار
  final TextDirection textDirection;

  @override
  void paint(Canvas canvas, Size size) {
    final (:low, :high) = EquityCurve.extremes(points);
    final span = high.value - low.value == 0 ? 1.0 : high.value - low.value;
    final t0 = points.first.time.millisecondsSinceEpoch.toDouble();
    final tSpan = math.max(1.0, points.last.time.millisecondsSinceEpoch - t0);
    final plotTop = band, plotHeight = math.max(1.0, size.height - band * 2);
    Offset at(EquityPoint p) => Offset(
          (p.time.millisecondsSinceEpoch - t0) / tSpan * size.width,
          plotTop + plotHeight - (p.value - low.value) / span * plotHeight,
        );
    // خط البداية (رأس المال الأول)
    final startY = at(points.first).dy;
    canvas.drawLine(Offset(0, startY), Offset(size.width, startY), Paint()..color = grid..strokeWidth = 1);
    final path = Path()..moveTo(at(points.first).dx, at(points.first).dy);
    for (final p in points.skip(1)) {
      final o = at(p);
      path.lineTo(o.dx, o.dy);
    }
    final area = Path.from(path)
      ..lineTo(size.width, plotTop + plotHeight)
      ..lineTo(0, plotTop + plotHeight)
      ..close();
    canvas.drawPath(area, Paint()..color = fill);
    canvas.drawPath(
      path,
      Paint()
        ..color = line
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.5
        ..strokeJoin = StrokeJoin.round,
    );
    // الأعلى والأدنى: نقطة + القيمة (فوق الأعلى، تحت الأدنى)
    void mark(EquityPoint p, String? label, {required bool above}) {
      if (label == null) return;
      final o = at(p);
      canvas.drawCircle(o, 3.5, Paint()..color = line);
      final tp = TextPainter(
        text: TextSpan(text: label, style: labelStyle),
        textDirection: textDirection,
        textScaler: textScaler,
        maxLines: 1,
        ellipsis: '…',
      )..layout(maxWidth: size.width);
      final x = (o.dx - tp.width / 2).clamp(0.0, math.max(0.0, size.width - tp.width)).toDouble();
      final y = above ? math.max(0.0, o.dy - tp.height - AppSpacing.xxs) : math.min(size.height - tp.height, o.dy + AppSpacing.xxs);
      tp.paint(canvas, Offset(x, y));
      tp.dispose();
    }

    mark(high, highLabel, above: true);
    mark(low, lowLabel, above: false);
  }

  @override
  bool shouldRepaint(EquityPainter old) =>
      old.points != points ||
      old.line != line ||
      old.fill != fill ||
      old.grid != grid ||
      old.band != band ||
      old.highLabel != highLabel ||
      old.lowLabel != lowLabel ||
      old.labelStyle != labelStyle ||
      old.textScaler != textScaler ||
      old.textDirection != textDirection;
}

/// قواعد الخادم بسطر واحد + "نتائج سابقة، وليست وعدًا"
class BacktestRulesCaption extends StatelessWidget {
  const BacktestRulesCaption({super.key, this.costPerUnit});

  /// من النتيجة (`cost_per_unit`)؛ قبل أي نتيجة = قيمة الخادم للذهب (B3: 0.25)
  final double? costPerUnit;

  /// B3: الخادم بيحطّ `cost_per_unit` للذهب 0.25 (طلب بيحطّو = 422)
  static const double goldCostPerUnit = 0.25;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final style = context.textTheme.labelSmall!.copyWith(color: context.colors.fg3);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(l10n.labPastNotPromise, style: style),
        Text(l10n.labRules(UnitText(l10n).iso(Formatters.trimZeros((costPerUnit ?? goldCostPerUnit).toStringAsFixed(2)))), style: style),
      ],
    );
  }
}

/// اختبار شغّال: الحالة + التقدّم + إلغاء
class BacktestProgressCard extends StatelessWidget {
  const BacktestProgressCard({
    super.key,
    required this.run,
    required this.onCancel,
    this.cancelling = false,
    this.wait = BacktestQueueWait.none,
    this.onKeepWaiting,
  });

  final BacktestRun run;
  final VoidCallback onCancel;
  final bool cancelling;

  /// R7c2: طابور طويل (60 ث = رسالة + Keep waiting؛ 5 د = وقفنا نسأل)
  final BacktestQueueWait wait;
  final VoidCallback? onKeepWaiting;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final status = statusText(l10n, run);
    if (wait == BacktestQueueWait.long || wait == BacktestQueueWait.gaveUp) return _waiting(context, l10n, status);
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(
            container: true,
            liveRegion: true,
            label: stripBidiIsolates(status),
            excludeSemantics: true,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Text(status, style: context.textTheme.titleSmall),
                const SizedBox(height: AppSpacing.xs),
                // ثابت (ولا حركة لا نهائية، متل تقليل الحركة)
                LinearProgressIndicator(
                  value: run.progress / 100,
                  color: context.colors.accent,
                  backgroundColor: context.colors.inset,
                  minHeight: 6,
                  borderRadius: BorderRadius.circular(AppRadii.pill),
                ),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.xs),
          Text(l10n.labRunningHint, style: context.textTheme.bodySmall),
          const SizedBox(height: AppSpacing.xs),
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: AppButton.secondary(label: l10n.labCancel, compact: true, loading: cancelling, onPressed: cancelling ? null : onCancel),
          ),
        ],
      ),
    );
  }

  /// الطابور طويل: رسالة (منطقة حيّة) + Keep waiting (قبل الـ 5 د) + Cancel
  /// (`DELETE` بيلغي الـ queued)
  Widget _waiting(BuildContext context, AppLocalizations l10n, String status) {
    final gaveUp = wait == BacktestQueueWait.gaveUp;
    final message = gaveUp ? l10n.labQueueGaveUp : l10n.labQueueLong;
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(
            container: true,
            liveRegion: true,
            label: stripBidiIsolates([status, message, if (gaveUp) l10n.labQueueGaveUpHint].join('. ')),
            excludeSemantics: true,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Icon(gaveUp ? Icons.hourglass_disabled_rounded : Icons.hourglass_top_rounded, size: AppSizes.iconMd, color: context.colors.fg2),
                    const SizedBox(width: AppSpacing.xs),
                    Expanded(child: Text(status, style: context.textTheme.titleSmall)),
                  ],
                ),
                const SizedBox(height: AppSpacing.xs),
                Text(message, style: context.textTheme.bodyMedium),
                if (gaveUp) Text(l10n.labQueueGaveUpHint, style: context.textTheme.bodySmall),
              ],
            ),
          ),
          const SizedBox(height: AppSpacing.sm),
          Wrap(
            spacing: AppSpacing.xs,
            runSpacing: AppSpacing.xs,
            children: [
              if (!gaveUp && onKeepWaiting != null) AppButton.secondary(label: l10n.labKeepWaiting, compact: true, onPressed: onKeepWaiting),
              AppButton.secondary(label: l10n.labCancel, compact: true, loading: cancelling, onPressed: cancelling ? null : onCancel),
            ],
          ),
        ],
      ),
    );
  }
}

/// صفقة وحدة (عقدة وحدة): رقم + اتجاه + نتيجة، الدخول والخروج بتوقيت الجهاز
class BacktestTradeRow extends StatelessWidget {
  const BacktestTradeRow({super.key, required this.trade, required this.precision});

  final BacktestTrade trade;
  final int precision;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final t = trade;
    final win = t.netPnl > 0, loss = t.netPnl < 0;
    final result = win ? l10n.labTradeWin : (loss ? l10n.labTradeLoss : l10n.labTradeEven);
    final color = win ? c.up : (loss ? c.down : c.fg2);
    final side = t.long ? l10n.directionLong : l10n.directionShort;
    // R9b: النسبة والأسعار معزولة بالعرض؛ المنطوق بلا عزل
    final u = UnitText(l10n);
    final pct = t.returnPct == null ? null : u.signedPercent(t.returnPct!);
    String price(double v) => u.number(v, decimals: precision);
    final entry = l10n.labTradeEntryAt(labDateTime(context, t.entryTime), price(t.entryPrice));
    final exitReason = exitReasonText(l10n, t.exitReason);
    final exit = [l10n.labTradeExitAt(labDateTime(context, t.exitTime), price(t.exitPrice)), if (exitReason.isNotEmpty) exitReason].join(' · ');
    final spoken = stripBidiIsolates([l10n.labTradeNumber('${t.number}'), side, [result, if (pct != null) pct].join(' '), entry, exit].join(', '));

    return Semantics(
      container: true,
      label: spoken,
      excludeSemantics: true,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: AppSpacing.xs),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(win ? Icons.check_rounded : (loss ? Icons.close_rounded : Icons.remove_rounded), size: AppSizes.iconMd, color: color),
            const SizedBox(width: AppSpacing.xs),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Wrap(
                    spacing: AppSpacing.xs,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Text('${l10n.labTradeNumber('${t.number}')} · $side', style: context.textTheme.titleSmall),
                      Text([result, if (pct != null) pct].join(' '), style: context.textTheme.bodyMedium!.copyWith(color: color)),
                    ],
                  ),
                  Text(entry, style: context.textTheme.bodySmall),
                  Text(exit, style: context.textTheme.bodySmall),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// نتيجة اختبار كـ slivers: شغّال = التقدّم؛ فشل / ملغى = رسالة؛ مكتمل =
/// الأرقام + المنحنى + القواعد + الصفقات (lazy). [onCancel] = زر الإلغاء.
List<Widget> backtestResultSlivers(
  BuildContext context,
  WidgetRef ref, {
  required BacktestRun run,
  required int precision,
  required VoidCallback onCancel,
  bool cancelling = false,
  BacktestQueueWait wait = BacktestQueueWait.none,
  VoidCallback? onKeepWaiting,
}) {
  final l10n = AppLocalizations.of(context)!;
  Widget box(Widget child, {double top = AppSpacing.md}) =>
      SliverToBoxAdapter(child: Padding(padding: EdgeInsets.only(top: top), child: child));

  switch (run.status) {
    case BacktestStatus.queued || BacktestStatus.running:
      return [
        box(BacktestProgressCard(run: run, onCancel: onCancel, cancelling: cancelling, wait: wait, onKeepWaiting: onKeepWaiting)),
      ];
    case BacktestStatus.failed:
      return [
        box(EmptyState(
          icon: Icons.error_outline_rounded,
          title: l10n.labFailed,
          // نص الخادم (إنجليزي) إذا بعت سبب
          message: run.error,
        )),
      ];
    case BacktestStatus.cancelled:
      return [box(EmptyState(icon: Icons.block_rounded, title: l10n.labCancelled))];
    case BacktestStatus.completed:
      final metrics = run.metrics;
      final tiles = metrics == null ? const <StatTileData>[] : backtestStatTiles(context, metrics, currency: run.moneyCurrency);
      return [
        box(LabSectionTitle(l10n.labResults)),
        if (tiles.isNotEmpty) box(StatTiles(tiles: tiles, perRow: 3), top: 0),
        if (run.equity.length >= 2) ...[
          box(LabSectionTitle(l10n.labEquity), top: AppSpacing.lg),
          box(AppCard(padding: const EdgeInsets.all(AppSpacing.sm), child: EquityCurve(points: run.equity)), top: 0),
        ],
        box(BacktestRulesCaption(costPerUnit: run.costPerUnit), top: AppSpacing.sm),
        box(LabSectionTitle(l10n.labTrades), top: AppSpacing.lg),
        _TradesSliver(id: run.id, precision: precision),
      ];
  }
}

class _TradesSliver extends ConsumerWidget {
  const _TradesSliver({required this.id, required this.precision});

  final String id;
  final int precision;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final trades = ref.watch(backtestTradesProvider(id));
    return trades.when(
      loading: () => const SliverToBoxAdapter(child: LoadingRegion(child: Skeleton(height: AppSpacing.huge * 2, radius: AppRadii.card))),
      error: (error, _) => SliverToBoxAdapter(
        child: Row(
          children: [
            Expanded(child: Text(l10n.labTradesError, style: context.textTheme.bodyMedium)),
            AppButton.ghost(label: l10n.tryAgain, compact: true, onPressed: () => ref.invalidate(backtestTradesProvider(id))),
          ],
        ),
      ),
      data: (state) {
        if (state.items.isEmpty) {
          return SliverToBoxAdapter(child: Text(l10n.labTradesEmpty, style: context.textTheme.bodyMedium));
        }
        return SliverMainAxisGroup(
          slivers: [
            SliverList.separated(
              itemCount: state.items.length,
              itemBuilder: (context, i) => BacktestTradeRow(trade: state.items[i], precision: precision),
              separatorBuilder: (context, _) => Divider(height: 1, color: context.colors.hairline),
            ),
            if (state.hasMore || state.moreFailed)
              SliverToBoxAdapter(
                child: Padding(
                  padding: const EdgeInsets.only(top: AppSpacing.xs),
                  child: AppButton.secondary(
                    label: state.moreFailed ? l10n.tryAgain : l10n.labShowMoreTrades,
                    loading: state.loadingMore,
                    onPressed: state.loadingMore ? null : () => ref.read(backtestTradesProvider(id).notifier).loadMore(),
                  ),
                ),
              ),
          ],
        );
      },
    );
  }
}
