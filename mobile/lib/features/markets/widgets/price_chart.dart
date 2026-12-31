import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:syncfusion_flutter_charts/charts.dart';

import '../../../core/format/western_digits.dart';
import '../../../core/format/formatters.dart';
import '../../../core/theme/theme_context.dart';
import '../../../core/widgets/direction_text.dart';
import '../../../l10n/app_localizations.dart';
import '../models/indicator_math.dart';
import '../models/market_models.dart';
import '../view_models/market_view_model.dart';

/// رسم الأسعار (Syncfusion): شموع / خط / مساحة + المؤشرات + مستويات AI setup حقيقي.
///
/// - السحب أفقيًا للتاريخ، القرص للتكبير، والضغط المطوّل لقراءة شمعة.
/// - الحركة بتصير بس لما يتغيّر الإطار أو النوع (350ms)؛ النبضات الحيّة
///   بتحدّث آخر شمعة بدون حركة.
/// - RSI و MACD بلوحات تحت الرسم ومحاذاة محورها مع الرسم الرئيسي.
/// - R7c: كل المؤشرات من [ChartIndicatorSeries] (`indicator_math.dart`، نفس قواعد
///   الخادم) مرسومة كسلاسل عادية؛ ولا مؤشر جاهز من Syncfusion.
/// R7a: مستويات AI setup حقيقي (من الخادم بس): خط لكل واحد موجود، مع تسميته
@immutable
final class ChartLevels {
  const ChartLevels({this.entry, this.stop, this.target});

  final double? entry;
  final double? stop;
  final double? target;

  bool get isEmpty => entry == null && stop == null && target == null;

  @override
  bool operator ==(Object other) =>
      other is ChartLevels && other.entry == entry && other.stop == stop && other.target == target;

  @override
  int get hashCode => Object.hash(entry, stop, target);
}

/// R7c: علامة إشارة على شمعة (شراء = مثلث تحت الشمعة، بيع = مثلث فوقها) - من الخادم بس
@immutable
final class ChartMarker {
  const ChartMarker({required this.time, required this.buy});

  final DateTime time;
  final bool buy;

  @override
  bool operator ==(Object other) => other is ChartMarker && other.time == time && other.buy == buy;

  @override
  int get hashCode => Object.hash(time, buy);
}

class PriceChart extends StatefulWidget {
  const PriceChart({
    super.key,
    required this.candles,
    required this.instrument,
    required this.timeframe,
    required this.chartType,
    required this.indicators,
    this.levels,
    this.markers = const [],
    this.height = mainHeight,
    this.animated = true,
  });

  final List<Candle> candles;
  final Instrument instrument;
  final Timeframe timeframe;
  final ChartType chartType;
  final Set<ChartIndicator> indicators;

  /// R7a: مستويات setup حقيقي (خطوط) - null = بدون
  final ChartLevels? levels;

  /// R7c: علامات إشارات الاستراتيجية (من `preview` الخادم) - فاضي = بدون
  final List<ChartMarker> markers;

  /// ارتفاع الرسم الرئيسي ([compactHeight] بتفاصيل الإشارة)
  final double height;

  /// H5b: false = ولا حركة (Low data mode)، متل "إزالة الحركة"
  final bool animated;

  static const double mainHeight = 300;
  static const double compactHeight = 220;
  static const double oscillatorHeight = 110;

  /// كم شمعة بتبيّن بأول فتحة (الباقي بالسحب)
  static const int visibleCandles = 80;

  /// R7c: أسماء سلاسل المؤشرات (للاختبارات)
  static const String smaName = 'SMA 20';
  static const String emaName = 'EMA 50';
  static const String bollingerBandName = 'BB band';
  static const String bollingerUpperName = 'BB upper';
  static const String bollingerMiddleName = 'BB middle';
  static const String bollingerLowerName = 'BB lower';
  static const String rsiName = 'RSI 14';
  static const String macdLineName = 'MACD';
  static const String macdSignalName = 'MACD signal';
  static const String macdHistogramName = 'MACD histogram';
  static const String buyMarkersName = 'Buy signals';
  static const String sellMarkersName = 'Sell signals';

  @override
  State<PriceChart> createState() => _PriceChartState();
}

class _PriceChartState extends State<PriceChart> {
  late final ZoomPanBehavior _zoom = ZoomPanBehavior(
    enablePinching: true,
    enablePanning: true,
    zoomMode: ZoomMode.x,
  );
  final Map<ChartIndicator, DateTimeAxisController> _oscillatorAxes = {};
  bool _animate = true;

  /// فهرس الشموع بالوقت - للقراءة بالضغط المطوّل بس، فبينبنى أول ما ينطلب
  /// (مش مع كل نبضة)
  Map<int, Candle>? _byTimeCache;
  Map<int, Candle> get _byTime =>
      _byTimeCache ??= {for (final c in widget.candles) c.time.millisecondsSinceEpoch: c};

  /// R7c: قيم المؤشرات - بتنحسب من جديد بس لما تتغيّر الشموع أو المؤشرات المطلوبة
  ChartIndicatorSeries? _indicatorCache;
  ChartIndicatorSeries get _ind => _indicatorCache ??=
      ChartIndicatorSeries.compute(widget.candles, wanted: widget.indicators);

  /// نقاط التوقّع من آخر شمعة: بتنحسب من جديد بس لما يتغيّر التوقّع أو آخر شمعة
  /// (≤ 11 نقطة)، وفهرسها بالوقت للقراءة بالضغط المطوّل

  /// نفس الـ instance بين النبضات (instance جديد كل build كان يصفّر القراءة المفتوحة)
  late TrackballBehavior _trackballBehavior;

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    _trackballBehavior = _trackball(context);
  }

  @override
  void didUpdateWidget(PriceChart old) {
    super.didUpdateWidget(old);
    if (old.timeframe != widget.timeframe || old.chartType != widget.chartType) {
      _animate = true;
      _oscillatorAxes.clear();
    }
    if (!identical(old.candles, widget.candles)) _byTimeCache = null;
    if (!identical(old.candles, widget.candles) || !setEquals(old.indicators, widget.indicators)) {
      _indicatorCache = null;
    }
  }

  int get _animationMs => !_animate || !widget.animated || context.reduceMotion ? 0 : 350;

  /// اللوحات تحت الرسم بتلحق مدى المحور الأفقي للرسم الرئيسي
  void _syncOscillators(ActualRangeChangedArgs args) {
    if (args.orientation != AxisOrientation.horizontal || _oscillatorAxes.isEmpty) return;
    final min = args.visibleMin;
    final max = args.visibleMax;
    if (min is! num || max is! num) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      for (final axis in _oscillatorAxes.values) {
        axis
          ..visibleMinimum = DateTime.fromMillisecondsSinceEpoch(min.toInt(), isUtc: true)
          ..visibleMaximum = DateTime.fromMillisecondsSinceEpoch(max.toInt(), isUtc: true);
      }
    });
  }

  (DateTimeIntervalType, int) get _autoScroll => switch (widget.timeframe) {
        Timeframe.d1 => (DateTimeIntervalType.days, PriceChart.visibleCandles),
        final tf => (DateTimeIntervalType.minutes, PriceChart.visibleCandles * tf.duration.inMinutes),
      };

  DateTimeAxis _xAxis({required bool visible, ValueChanged<DateTimeAxisController>? onCreated}) {
    final c = context.colors;
    final (type, delta) = _autoScroll;
    return DateTimeAxis(
      isVisible: visible,
      autoScrollingDelta: delta,
      autoScrollingDeltaType: type,
      autoScrollingMode: AutoScrollingMode.end,
      majorGridLines: MajorGridLines(width: 0.5, color: c.chart.grid),
      axisLine: const AxisLine(width: 0),
      majorTickLines: const MajorTickLines(size: 0),
      edgeLabelPlacement: EdgeLabelPlacement.shift,
      labelStyle: context.textTheme.labelSmall,
      onRendererCreated: onCreated,
    );
  }

  /// ملخّص نصي للرسم (للقارئ الصوتي): آخر سعر + التغيّر بكلمة الاتجاه + أعلى/أدنى
  /// على الشموع الظاهرة
  String _summary(AppLocalizations l10n) {
    final candles = widget.candles;
    if (candles.isEmpty) return '';
    final visible = candles.length > PriceChart.visibleCandles
        ? candles.sublist(candles.length - PriceChart.visibleCandles)
        : candles;
    final first = visible.first.open;
    final last = visible.last.close;
    var high = visible.first.high, low = visible.first.low;
    for (final c in visible) {
      if (c.high > high) high = c.high;
      if (c.low < low) low = c.low;
    }
    final format = widget.instrument.format;
    final chart = l10n.chartLabel(
      widget.instrument.symbol,
      widget.timeframe.label,
      format(last),
      DirectionText.semanticLabel(l10n, first == 0 ? 0 : (last - first) / first * 100),
      format(high),
      format(low),
    );
    final levels = widget.levels;
    final withLevels = levels == null || levels.isEmpty
        ? chart
        : [
            chart,
            if (levels.entry case final v?) '${l10n.zoneEntry} ${format(v)}',
            if (levels.stop case final v?) '${l10n.zoneStop} ${format(v)}',
            if (levels.target case final v?) '${l10n.zoneTarget} ${format(v)}',
          ].join(', ');
    return withLevels;
  }

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final precision = widget.instrument.precision;
    final oscillators = [for (final i in ChartIndicator.values) if (i.isOscillator && widget.indicators.contains(i)) i];
    final animationMs = _animationMs;
    // بعد أول رسم، النبضات ما بتعيد الحركة
    if (_animate) WidgetsBinding.instance.addPostFrameCallback((_) => _animate = false);

    return Semantics(
      label: _summary(l10n),
      child: RepaintBoundary(
        child: Column(
          children: [
            SizedBox(
              height: widget.height,
              child: SfCartesianChart(
                key: ValueKey((widget.timeframe, widget.chartType)),
                plotAreaBorderWidth: 0,
                margin: EdgeInsets.zero,
                zoomPanBehavior: _zoom,
                trackballBehavior: _trackballBehavior,
                onActualRangeChanged: _syncOscillators,
                primaryXAxis: _xAxis(visible: oscillators.isEmpty),
                primaryYAxis: NumericAxis(
                  opposedPosition: true,
                  anchorRangeToVisiblePoints: true,
                  majorGridLines: MajorGridLines(width: 0.5, color: c.chart.grid),
                  axisLine: const AxisLine(width: 0),
                  majorTickLines: const MajorTickLines(size: 0),
                  labelStyle: context.type.numSmall,
                  axisLabelFormatter: (d) =>
                      ChartAxisLabel(d.value.toStringAsFixed(precision), context.type.numSmall),
                  plotBands: _zones(context),
                ),
                series: <CartesianSeries<dynamic, DateTime>>[
                  _series(context, animationMs),
                  ..._overlaySeries(context, animationMs),
                  ..._markerSeries(context),
                ],
              ),
            ),
            for (final indicator in oscillators)
              SizedBox(
                height: PriceChart.oscillatorHeight,
                child: _oscillator(context, indicator, isLast: indicator == oscillators.last),
              ),
          ],
        ),
      ),
    );
  }

  CartesianSeries<Candle, DateTime> _series(BuildContext context, int animationMs) {
    final c = context.colors;
    final candles = widget.candles;
    DateTime x(Candle k, int _) => k.time;
    return switch (widget.chartType) {
      ChartType.candles => CandleSeries<Candle, DateTime>(
          dataSource: candles,
          xValueMapper: x,
          openValueMapper: (k, _) => k.open,
          highValueMapper: (k, _) => k.high,
          lowValueMapper: (k, _) => k.low,
          closeValueMapper: (k, _) => k.close,
          bullColor: c.up,
          bearColor: c.down,
          // صاعدة مفرّغة وهابطة معبّاة: الاتجاه بالشكل كمان، مش باللون بس
          enableSolidCandles: false,
          animationDuration: animationMs.toDouble(),
          name: widget.instrument.symbol,
        ),
      ChartType.line => LineSeries<Candle, DateTime>(
          dataSource: candles,
          xValueMapper: x,
          yValueMapper: (k, _) => k.close,
          color: c.fg,
          width: 1.5,
          animationDuration: animationMs.toDouble(),
          name: widget.instrument.symbol,
        ),
      ChartType.area => AreaSeries<Candle, DateTime>(
          dataSource: candles,
          xValueMapper: x,
          yValueMapper: (k, _) => k.close,
          gradient: LinearGradient(
            begin: Alignment.topCenter,
            end: Alignment.bottomCenter,
            colors: [c.fg.withValues(alpha: 0.18), c.fg.withValues(alpha: 0)],
          ),
          borderColor: c.fg,
          borderWidth: 1.5,
          animationDuration: animationMs.toDouble(),
          name: widget.instrument.symbol,
        ),
    };
  }

  /// R7c: SMA 20 · EMA 50 · Bollinger 20 / 2 من [ChartIndicatorSeries] (نفس الشكل
  /// يلي كان: نفس الألوان والسماكات، والنطاق بتعبئة خفيفة)
  List<CartesianSeries<dynamic, DateTime>> _overlaySeries(BuildContext context, int animationMs) {
    final chart = context.colors.chart;
    final on = widget.indicators;
    final ind = _ind;
    LineSeries<IndicatorPoint, DateTime> line(String name, List<IndicatorPoint> data, Color color, double width) =>
        LineSeries<IndicatorPoint, DateTime>(
          name: name,
          dataSource: data,
          xValueMapper: (p, _) => p.time,
          yValueMapper: (p, _) => p.value,
          color: color,
          width: width,
          enableTooltip: false,
          enableTrackball: false,
          animationDuration: animationMs.toDouble(),
        );
    LineSeries<BandPoint, DateTime> bandLine(String name, double Function(BandPoint) y) => LineSeries<BandPoint, DateTime>(
          name: name,
          dataSource: ind.bollinger,
          xValueMapper: (p, _) => p.time,
          yValueMapper: (p, _) => y(p),
          color: chart.indicator3,
          width: 1,
          enableTooltip: false,
          enableTrackball: false,
          animationDuration: animationMs.toDouble(),
        );
    return [
      if (on.contains(ChartIndicator.bollinger)) ...[
        RangeAreaSeries<BandPoint, DateTime>(
          name: PriceChart.bollingerBandName,
          dataSource: ind.bollinger,
          xValueMapper: (p, _) => p.time,
          highValueMapper: (p, _) => p.upper,
          lowValueMapper: (p, _) => p.lower,
          color: chart.indicator3.withValues(alpha: 0.08),
          borderWidth: 0,
          enableTooltip: false,
          enableTrackball: false,
          animationDuration: animationMs.toDouble(),
        ),
        bandLine(PriceChart.bollingerUpperName, (p) => p.upper),
        bandLine(PriceChart.bollingerMiddleName, (p) => p.middle),
        bandLine(PriceChart.bollingerLowerName, (p) => p.lower),
      ],
      if (on.contains(ChartIndicator.sma)) line(PriceChart.smaName, ind.sma, chart.indicator1, 1.5),
      if (on.contains(ChartIndicator.ema)) line(PriceChart.emaName, ind.ema, chart.indicator2, 1.5),
    ];
  }

  /// R7c: مثلث تحت الشمعة للشراء وفوقها للبيع (الشكل مش اللون بس). علامة
  /// وقتها مش بين الشموع المرسومة ما بتنرسم.
  List<CartesianSeries<dynamic, DateTime>> _markerSeries(BuildContext context) {
    if (widget.markers.isEmpty) return const [];
    final c = context.colors;
    final byTime = _byTime;
    final buys = <(DateTime, double)>[], sells = <(DateTime, double)>[];
    for (final m in widget.markers) {
      final candle = byTime[m.time.millisecondsSinceEpoch];
      if (candle == null) continue;
      final pad = (candle.high - candle.low).abs() * 0.3;
      (m.buy ? buys : sells).add((candle.time, m.buy ? candle.low - pad : candle.high + pad));
    }
    ScatterSeries<(DateTime, double), DateTime> scatter(String name, List<(DateTime, double)> data, Color color, DataMarkerType shape) =>
        ScatterSeries<(DateTime, double), DateTime>(
          name: name,
          dataSource: data,
          xValueMapper: (p, _) => p.$1,
          yValueMapper: (p, _) => p.$2,
          color: color,
          markerSettings: MarkerSettings(isVisible: true, shape: shape, width: 9, height: 9, color: color, borderWidth: 0),
          enableTooltip: false,
          enableTrackball: false,
          animationDuration: 0,
        );
    return [
      if (buys.isNotEmpty) scatter(PriceChart.buyMarkersName, buys, c.up, DataMarkerType.triangle),
      if (sells.isNotEmpty) scatter(PriceChart.sellMarkersName, sells, c.down, DataMarkerType.invertedTriangle),
    ];
  }

  Widget _oscillator(BuildContext context, ChartIndicator indicator, {required bool isLast}) {
    final c = context.colors;
    final data = widget.candles;
    DateTime x(Candle k, int _) => k.time;
    final ind = _ind;
    // R7c: سلاسل عادية من [ChartIndicatorSeries] بدل RsiIndicator / MacdIndicator
    final List<CartesianSeries<dynamic, DateTime>> technical = switch (indicator) {
      ChartIndicator.rsi => [
          LineSeries<IndicatorPoint, DateTime>(
            name: PriceChart.rsiName,
            dataSource: ind.rsi,
            xValueMapper: (p, _) => p.time,
            yValueMapper: (p, _) => p.value,
            color: c.chart.indicator1,
            width: 1.5,
            enableTooltip: false,
            enableTrackball: false,
            animationDuration: 0,
          ),
        ],
      _ => [
          ColumnSeries<MacdPoint, DateTime>(
            name: PriceChart.macdHistogramName,
            dataSource: [for (final p in ind.macd) if (p.histogram != null) p],
            xValueMapper: (p, _) => p.time,
            yValueMapper: (p, _) => p.histogram,
            pointColorMapper: (p, _) => p.histogram! >= 0 ? c.up.withValues(alpha: 0.5) : c.down.withValues(alpha: 0.5),
            enableTooltip: false,
            enableTrackball: false,
            animationDuration: 0,
          ),
          LineSeries<MacdPoint, DateTime>(
            name: PriceChart.macdLineName,
            dataSource: ind.macd,
            xValueMapper: (p, _) => p.time,
            yValueMapper: (p, _) => p.macd,
            color: c.chart.indicator1,
            width: 1.5,
            enableTooltip: false,
            enableTrackball: false,
            animationDuration: 0,
          ),
          LineSeries<MacdPoint, DateTime>(
            name: PriceChart.macdSignalName,
            dataSource: [for (final p in ind.macd) if (p.signal != null) p],
            xValueMapper: (p, _) => p.time,
            yValueMapper: (p, _) => p.signal,
            color: c.chart.indicator2,
            width: 1.5,
            enableTooltip: false,
            enableTrackball: false,
            animationDuration: 0,
          ),
        ],
    };
    return Stack(
      children: [
        SfCartesianChart(
          key: ValueKey((indicator, widget.timeframe, widget.chartType)),
          plotAreaBorderWidth: 0,
          margin: const EdgeInsets.only(top: AppSpacing.xs),
          primaryXAxis: _xAxis(
            visible: isLast,
            onCreated: (controller) => _oscillatorAxes[indicator] = controller,
          ),
          primaryYAxis: NumericAxis(
            opposedPosition: true,
            majorGridLines: MajorGridLines(width: 0.5, color: c.chart.grid),
            axisLine: const AxisLine(width: 0),
            majorTickLines: const MajorTickLines(size: 0),
            labelStyle: context.type.numSmall,
            minimum: indicator == ChartIndicator.rsi ? 0 : null,
            maximum: indicator == ChartIndicator.rsi ? 100 : null,
            interval: indicator == ChartIndicator.rsi ? 50 : null,
            axisLabelFormatter: indicator == ChartIndicator.macd
                ? (d) => ChartAxisLabel(d.value.toStringAsFixed(widget.instrument.precision), context.type.numSmall)
                : null,
            // خطّي 70 / 30 (كانوا جوّا مؤشر Syncfusion)
            plotBands: indicator == ChartIndicator.rsi
                ? [
                    for (final level in const [ChartIndicatorSettings.rsiOverbought, ChartIndicatorSettings.rsiOversold])
                      PlotBand(start: level, end: level, borderColor: c.chart.crosshair, borderWidth: 1),
                  ]
                : const [],
          ),
          // سلسلة مخفية على محور مخفي: بتعطي المحور الأفقي مداه بدون ما تأثر بالرأسي
          axes: const [NumericAxis(name: 'hidden', isVisible: false)],
          series: [
            LineSeries<Candle, DateTime>(
              dataSource: data,
              xValueMapper: x,
              yValueMapper: (k, _) => k.close,
              yAxisName: 'hidden',
              width: 0,
              color: Colors.transparent,
              enableTooltip: false,
              enableTrackball: false,
              animationDuration: 0,
            ),
            ...technical,
          ],
        ),
        PositionedDirectional(
          start: AppSpacing.xs,
          top: AppSpacing.xs,
          child: Text(
            indicator == ChartIndicator.rsi ? 'RSI 14' : 'MACD 12 26 9',
            style: context.textTheme.labelSmall,
          ),
        ),
      ],
    );
  }

  List<PlotBand> _zones(BuildContext context) {
    final levels = widget.levels;
    if (levels == null || levels.isEmpty) return const [];
    return _levelLines(context, levels);
  }

  /// R7a: خط لكل مستوى حقيقي (start = end = خط بـ Syncfusion) + تسميته
  List<PlotBand> _levelLines(BuildContext context, ChartLevels levels) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    PlotBand line(double value, Color color, String label) => PlotBand(
          start: value,
          end: value,
          borderColor: color,
          borderWidth: 1.5,
          dashArray: const [6, 3],
          text: '$label ${widget.instrument.format(value)}',
          textStyle: context.textTheme.labelSmall!.copyWith(color: color),
          horizontalTextAlignment: TextAnchor.start,
          verticalTextAlignment: TextAnchor.end,
        );
    return [
      if (levels.target case final v?) line(v, c.up, l10n.zoneTarget),
      if (levels.entry case final v?) line(v, c.accent, l10n.zoneEntry),
      if (levels.stop case final v?) line(v, c.down, l10n.zoneStop),
    ];
  }

  TrackballBehavior _trackball(BuildContext context) {
    final c = context.colors;
    return TrackballBehavior(
      enable: true,
      activationMode: ActivationMode.longPress,
      tooltipDisplayMode: TrackballDisplayMode.groupAllPoints,
      lineColor: c.chart.crosshair,
      lineDashArray: const [4, 4],
      builder: (context, details) {
        final x = details.groupingModeInfo?.points.firstOrNull?.x ?? details.point?.x;
        if (x is! DateTime) return const SizedBox.shrink();
        final candle = _byTime[x.millisecondsSinceEpoch];
        return candle == null ? const SizedBox.shrink() : _CandleReadout(candle: candle, instrument: widget.instrument);
      },
    );
  }
}

/// قراءة شمعة (الضغط المطوّل): الوقت + O/H/L/C بالتسميات المترجمة
class _CandleReadout extends StatelessWidget {
  const _CandleReadout({required this.candle, required this.instrument});

  final Candle candle;
  final Instrument instrument;

  @override
  Widget build(BuildContext context) {
    final c = context.colors;
    final l10n = AppLocalizations.of(context)!;
    final local = candle.time.toLocal();
    final when = westernDigits('${MaterialLocalizations.of(context).formatShortDate(local)} ${Formatters.clock(local)}');
    Widget row(String label, double value) => Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('$label ', style: context.textTheme.labelSmall),
            Text(instrument.format(value), style: context.type.numSmall.copyWith(color: c.fg)),
          ],
        );
    return DecoratedBox(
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
            Text(when, style: context.textTheme.labelSmall),
            row(l10n.ohlcOpen, candle.open),
            row(l10n.ohlcHigh, candle.high),
            row(l10n.ohlcLow, candle.low),
            row(l10n.ohlcClose, candle.close),
          ],
        ),
      ),
    );
  }
}
