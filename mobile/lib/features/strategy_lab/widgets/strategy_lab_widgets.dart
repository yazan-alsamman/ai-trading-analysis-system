import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/format/formatters.dart';
import '../../../core/network/api_exception.dart';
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

/// سطر الإشارة الحالية (عقدة وحدة للقارئ الصوتي): Buy / Sell / No signal + الوقت
/// + السبب، وسطر "السوق مغلق" إذا مغلق. [title] = اسم الاستراتيجية (بالكرت).
class StrategySignalSummary extends ConsumerWidget {
  const StrategySignalSummary({super.key, required this.query, required this.symbol, this.title, this.compact = false});

  final StrategySignalQuery query;
  final String symbol;
  final String? title;

  /// بالكرت: الخطأ بلا زر نص (زر أيقونة) حتى ما يتزاحم مع أزرار التبويب
  final bool compact;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context)!;
    final c = context.colors;
    final signal = ref.watch(strategySignalProvider(query));
    final closed = ref.watch(marketStatusProvider(symbol))?.isClosed ?? false;

    return signal.when(
      skipLoadingOnRefresh: false,
      loading: () => const LoadingRegion(child: Skeleton(height: AppSpacing.huge, radius: AppRadii.card)),
      error: (error, _) {
        final offline = error is ApiException && error.isOffline;
        final text = offline ? l10n.labSignalOffline : l10n.labSignalError;
        void retry() => ref.invalidate(strategySignalProvider(query));
        return Row(
          children: [
            ExcludeSemantics(
              child: Icon(offline ? Icons.cloud_off_rounded : Icons.error_outline_rounded, size: AppSizes.iconMd, color: c.fg2),
            ),
            const SizedBox(width: AppSpacing.xs),
            Expanded(child: Text(text, style: context.textTheme.bodyMedium)),
            if (compact)
              IconButton(onPressed: retry, tooltip: l10n.tryAgain, icon: const Icon(Icons.refresh_rounded))
            else
              AppButton.ghost(label: l10n.tryAgain, compact: true, onPressed: retry),
          ],
        );
      },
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
List<StatTileData> backtestStatTiles(BuildContext context, BacktestMetrics m, {int? max}) {
  final l10n = AppLocalizations.of(context)!;
  final c = context.colors;
  Color? signColor(double v) => v > 0 ? c.up : (v < 0 ? c.down : null);
  final tiles = [
    if (m.totalReturnPct case final v?)
      StatTileData(
        icon: Icons.trending_up_rounded,
        value: signedPercent(v),
        label: l10n.labStatReturn,
        spoken: l10n.labStatReturnSpoken(signedPercent(v)),
        valueColor: signColor(v),
      ),
    if (m.winRatePct case final v?)
      StatTileData(
        icon: Icons.percent_rounded,
        value: '${v.toStringAsFixed(1)}%',
        label: l10n.labStatWinRate,
        spoken: l10n.labStatWinRateSpoken('${v.toStringAsFixed(1)}%'),
      ),
    if (m.trades case final v?)
      StatTileData(icon: Icons.swap_vert_rounded, value: '$v', label: l10n.labStatTrades, spoken: l10n.labStatTradesSpoken('$v')),
    if (m.averageTrade case final v?)
      StatTileData(
        icon: Icons.functions_rounded,
        value: signedAmount(v),
        label: l10n.labStatAvgTrade,
        spoken: l10n.labStatAvgTradeSpoken(signedAmount(v)),
        valueColor: signColor(v),
      ),
    if (m.maxDrawdownPct case final v?)
      StatTileData(
        icon: Icons.south_rounded,
        value: signedPercent(-v.abs()),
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

/// منحنى رأس المال (CustomPaint، محايد) + ملخّص نصي للقارئ الصوتي
class EquityCurve extends StatelessWidget {
  const EquityCurve({super.key, required this.points, this.height = 140});

  final List<EquityPoint> points;
  final double height;

  static String spokenSummary(AppLocalizations l10n, List<EquityPoint> points) {
    var low = points.first.value, high = points.first.value;
    for (final p in points) {
      low = math.min(low, p.value);
      high = math.max(high, p.value);
    }
    String f(double v) => Formatters.grouped(v, decimals: 2);
    return l10n.labEquitySpoken(f(points.first.value), f(points.last.value), f(low), f(high));
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    if (points.length < 2) return const SizedBox.shrink();
    final c = context.colors;
    return Semantics(
      container: true,
      label: '${l10n.labEquity}. ${spokenSummary(l10n, points)}',
      excludeSemantics: true,
      child: SizedBox(
        height: height,
        width: double.infinity,
        child: CustomPaint(painter: _EquityPainter(points: points, line: c.fg, fill: c.fg.withValues(alpha: 0.08), grid: c.chart.grid)),
      ),
    );
  }
}

class _EquityPainter extends CustomPainter {
  _EquityPainter({required this.points, required this.line, required this.fill, required this.grid});

  final List<EquityPoint> points;
  final Color line;
  final Color fill;
  final Color grid;

  @override
  void paint(Canvas canvas, Size size) {
    var low = points.first.value, high = points.first.value;
    for (final p in points) {
      low = math.min(low, p.value);
      high = math.max(high, p.value);
    }
    final span = high - low == 0 ? 1.0 : high - low;
    final t0 = points.first.time.millisecondsSinceEpoch.toDouble();
    final tSpan = math.max(1.0, points.last.time.millisecondsSinceEpoch - t0);
    Offset at(EquityPoint p) => Offset(
          (p.time.millisecondsSinceEpoch - t0) / tSpan * size.width,
          size.height - (p.value - low) / span * (size.height - 4) - 2,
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
      ..lineTo(size.width, size.height)
      ..lineTo(0, size.height)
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
  }

  @override
  bool shouldRepaint(_EquityPainter old) => old.points != points || old.line != line || old.fill != fill || old.grid != grid;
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
        Text(l10n.labRules(Formatters.trimZeros((costPerUnit ?? goldCostPerUnit).toStringAsFixed(2))), style: style),
      ],
    );
  }
}

/// اختبار شغّال: الحالة + التقدّم + إلغاء
class BacktestProgressCard extends StatelessWidget {
  const BacktestProgressCard({super.key, required this.run, required this.onCancel, this.cancelling = false});

  final BacktestRun run;
  final VoidCallback onCancel;
  final bool cancelling;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context)!;
    final status = statusText(l10n, run);
    return AppCard(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Semantics(
            container: true,
            liveRegion: true,
            label: status,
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
    final pct = t.returnPct == null ? null : signedPercent(t.returnPct!);
    String price(double v) => Formatters.grouped(v, decimals: precision);
    final entry = l10n.labTradeEntryAt(labDateTime(context, t.entryTime), price(t.entryPrice));
    final exitReason = exitReasonText(l10n, t.exitReason);
    final exit = [l10n.labTradeExitAt(labDateTime(context, t.exitTime), price(t.exitPrice)), if (exitReason.isNotEmpty) exitReason].join(' · ');
    final spoken = [l10n.labTradeNumber('${t.number}'), side, [result, if (pct != null) pct].join(' '), entry, exit].join(', ');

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
}) {
  final l10n = AppLocalizations.of(context)!;
  Widget box(Widget child, {double top = AppSpacing.md}) =>
      SliverToBoxAdapter(child: Padding(padding: EdgeInsets.only(top: top), child: child));

  switch (run.status) {
    case BacktestStatus.queued || BacktestStatus.running:
      return [box(BacktestProgressCard(run: run, onCancel: onCancel, cancelling: cancelling))];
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
      final tiles = metrics == null ? const <StatTileData>[] : backtestStatTiles(context, metrics);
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
