// R7c Part A: مؤشرات الرسم = قواعد الخادم (`libs/indicators/trading_indicators`).
// الأرقام المتوقّعة محسوبة بكود الخادم نفسه (pandas، core.py / trend.py /
// momentum.py / volatility.py) على نفس الشموع الثابتة تحت، ومنسوخة هون.

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:syncfusion_flutter_charts/charts.dart';

import 'package:trading_app/features/markets/models/indicator_math.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/markets/view_models/market_view_model.dart';
import 'package:trading_app/features/markets/widgets/price_chart.dart';

import '../../helpers/test_app.dart';

/// 16 شمعة بلا حركة (2000) ثم موجة: `round(2000 + 12 sin(i/4) + 0.37 (i % 7), 2)`
const fixture = <double>[
  2000.0, 2000.0, 2000.0, 2000.0, 2000.0, 2000.0, 2000.0, 2000.0, 2000.0, 2000.0, //
  2000.0, 2000.0, 2000.0, 2000.0, 2000.0, 2000.0, 1991.66, 1990.37, 1989.75, 1989.86,
  1990.71, 1989.69, 1991.9, 1994.64, 1997.76, 2001.08, 2004.43, 2007.62, 2007.88, 2010.25,
  2012.0, 2013.05, 2013.35, 2012.92, 2011.8, 2007.5, 2005.32, 2002.83, 2000.21, 1997.65,
  1995.32, 1993.4, 1989.44, 1988.73, 1988.74, 1989.5, 1990.97, 1993.11, 1995.78, 1996.27,
  1999.57, 2002.93, 2006.15, 2009.06, 2011.5, 2013.33, 2011.89, 2012.29, 2011.96, 2010.93,
  2009.28, 2007.16, 2004.7, 1999.5, 1996.92, 1994.55, 1992.57, 1991.12, 1990.31, 1990.22,
];

/// حركة مع شموع بلا تغيير بالنص (المكتبة القديمة ما كانت تنقّص المتوسطات عليها)
const mixed = <double>[
  10.0, 11.0, 12.0, 11.5, 11.5, 11.5, 12.5, 13.0, 12.0, 12.0, //
  12.4, 12.1, 11.9, 12.6, 12.6, 12.6, 13.1, 12.8, 12.8, 13.4,
];

void expectValues(List<double?> actual, Map<int, double?> expected, {double tolerance = 1e-9}) {
  for (final MapEntry(key: i, value: v) in expected.entries) {
    if (v == null) {
      expect(actual[i], isNull, reason: 'index $i is warm-up');
    } else {
      expect(actual[i], closeTo(v, tolerance), reason: 'index $i');
    }
  }
}

List<Candle> candlesOf(List<double> closes) => [
      for (final (i, c) in closes.indexed)
        Candle(
          time: DateTime.utc(2026, 12, 1).add(Duration(hours: i)),
          open: c,
          high: c + 1,
          low: c - 1,
          close: c,
          volume: 0,
        ),
    ];

void main() {
  group('indicator math = server formulas (R7c)', () {
    test('SMA 20 starts at bar 19', () {
      expectValues(smaOf(fixture, 20), {
        18: null,
        19: 1998.0819999999999,
        20: 1997.6174999999998,
        45: 2002.5970000000002,
        69: 2003.297,
      });
    });

    test('EMA is SMA-seeded (9 and 50)', () {
      expectValues(emaOf(fixture, 9), {7: null, 8: 2000.0, 9: 2000.0, 30: 2004.677987001971, 69: 1995.5677103128648});
      expectValues(emaOf(fixture, 50), {48: null, 49: 1999.1098000000002, 50: 1999.1278470588238, 69: 2000.6405263362371});
    });

    test('RSI 14: 50 on flat bars, first value at bar 14', () {
      expectValues(rsiOf(fixture, 14), {
        13: null,
        14: 50.0,
        15: 50.0,
        16: 0.0,
        17: 0.0,
        25: 64.26197947895164,
        40: 34.52551352987632,
        69: 29.700542921992874,
      });
    });

    test('RSI decays both averages on an unchanged close', () {
      expectValues(rsiOf(mixed, 5), {
        4: null,
        5: 80.0,
        6: 86.66666666666666,
        10: 68.16223067173638,
        14: 67.43434718404625,
        19: 76.41327747525591,
      });
    });

    test('RSI of a market that never moves is 50 everywhere', () {
      final flat = List<double>.filled(30, 1999.5);
      expectValues(rsiOf(flat, 14), {13: null, 14: 50.0, 29: 50.0});
    });

    test('MACD 12 26 9: the fast EMA starts with the slow one (TA-Lib)', () {
      final m = macdOf(fixture);
      expectValues(m.macd, {
        24: null,
        25: -3.2567948717951367,
        26: -2.1796723646725695,
        33: 3.266831501277693,
        34: 3.434216846867912,
        50: -2.0195070127133476,
        69: -2.709054527834269,
      });
      expectValues(m.signal, {32: null, 33: 0.46819332936406177, 34: 1.0613980328648318, 50: -2.2062930689186517, 69: -0.535844243714599});
      expectValues(m.histogram, {32: null, 33: 2.7986381719136313, 34: 2.37281881400308, 50: 0.18678605620530409, 69: -2.1732102841196697});
    });

    test('MACD of a flat market is 0', () {
      final m = macdOf(List<double>.filled(30, 1999.5));
      expectValues(m.macd, {24: null, 25: 0.0, 29: 0.0});
    });

    test('Bollinger 20 / 2 uses the population standard deviation', () {
      final b = bollingerOf(fixture);
      expectValues(b.upper, {18: null, 19: 2005.783949363635, 20: 2005.8994390845378, 30: 2012.6640516073512, 69: 2019.413141101393}, tolerance: 1e-7);
      expectValues(b.middle, {18: null, 19: 1998.0819999999999, 30: 1998.48, 69: 2003.297});
      expectValues(b.lower, {18: null, 19: 1990.3800506363648, 20: 1989.3355609154619, 30: 1984.2959483926488, 69: 1987.180858898607}, tolerance: 1e-7);
    });

    test('Bollinger of a flat market collapses onto the middle', () {
      final b = bollingerOf(List<double>.filled(30, 1999.5));
      expectValues(b.upper, {18: null, 19: 1999.5, 29: 1999.5});
      expectValues(b.lower, {19: 1999.5, 29: 1999.5});
    });

    test('too few candles = no values, never an error', () {
      expect(rsiOf([1, 2, 3], 14).every((v) => v == null), isTrue);
      expect(macdOf([1, 2, 3]).macd.every((v) => v == null), isTrue);
      expect(bollingerOf([1, 2, 3]).upper.every((v) => v == null), isTrue);
      expect(emaOf(const [], 9), isEmpty);
    });

    test('ChartIndicatorSeries keeps only valid points and computes only what is wanted', () {
      final candles = candlesOf(fixture);
      final s = ChartIndicatorSeries.compute(candles, wanted: const {ChartIndicator.rsi, ChartIndicator.macd});
      expect(s.sma, isEmpty);
      expect(s.bollinger, isEmpty);
      expect(s.rsi.length, fixture.length - 14);
      expect(s.rsi.first.time, candles[14].time);
      expect(s.rsi.first.value, 50.0);
      expect(s.macd.first.time, candles[25].time);
      expect(s.macd.first.signal, isNull);
      expect(s.macd.firstWhere((p) => p.signal != null).time, candles[33].time);
    });
  });

  group('the chart draws only the indicator module (R7c)', () {
    Future<SfCartesianChart> pumpChart(WidgetTester tester, Set<ChartIndicator> indicators) async {
      usePhoneSize(tester, height: 1400);
      await tester.pumpWidget(await testScope(TestApp(
        home: Scaffold(
          body: SingleChildScrollView(
            child: PriceChart(
              candles: candlesOf(fixture),
              instrument: const Instrument(symbol: 'XAU/USD', kind: MarketKind.commodity, precision: 2),
              timeframe: Timeframe.h1,
              chartType: ChartType.candles,
              indicators: indicators,
              animated: false,
            ),
          ),
        ),
      )));
      await tester.pumpAndSettle();
      return tester.widget<SfCartesianChart>(find.byType(SfCartesianChart).first);
    }

    List<CartesianSeries<dynamic, DateTime>> allSeries(WidgetTester tester) => [
          for (final chart in tester.widgetList<SfCartesianChart>(find.byType(SfCartesianChart)))
            ...chart.series.cast<CartesianSeries<dynamic, DateTime>>(),
        ];

    testWidgets('no Syncfusion technical indicator; overlay values come from the module', (tester) async {
      final main = await pumpChart(tester, {ChartIndicator.sma, ChartIndicator.ema, ChartIndicator.bollinger});
      for (final chart in tester.widgetList<SfCartesianChart>(find.byType(SfCartesianChart))) {
        expect(chart.indicators, isEmpty);
      }
      final named = {for (final s in main.series) s.name: s};
      final sma = named[PriceChart.smaName]!.dataSource!.cast<IndicatorPoint>();
      expect(sma.first.value, closeTo(1998.0819999999999, 1e-9));
      expect(sma.last.value, closeTo(2003.297, 1e-9));
      final ema = named[PriceChart.emaName]!.dataSource!.cast<IndicatorPoint>();
      expect(ema.last.value, closeTo(2000.6405263362371, 1e-9));
      final band = named[PriceChart.bollingerBandName]!.dataSource!.cast<BandPoint>();
      expect(band.first.upper, closeTo(2005.783949363635, 1e-7));
      expect(band.first.lower, closeTo(1990.3800506363648, 1e-7));
      expect(named.keys, containsAll([PriceChart.bollingerUpperName, PriceChart.bollingerMiddleName, PriceChart.bollingerLowerName]));
    });

    testWidgets('RSI and MACD panels draw module values', (tester) async {
      await pumpChart(tester, {ChartIndicator.rsi, ChartIndicator.macd});
      final named = {for (final s in allSeries(tester)) if (s.name != null) s.name!: s};
      final rsi = named[PriceChart.rsiName]!.dataSource!.cast<IndicatorPoint>();
      expect(rsi.first.value, 50.0); // flat bars = 50, like the server
      expect(rsi.last.value, closeTo(29.700542921992874, 1e-9));
      final macd = named[PriceChart.macdLineName]!.dataSource!.cast<MacdPoint>();
      expect(macd.first.macd, closeTo(-3.2567948717951367, 1e-9));
      final signal = named[PriceChart.macdSignalName]!.dataSource!.cast<MacdPoint>();
      expect(signal.first.signal, closeTo(0.46819332936406177, 1e-9));
      expect(named[PriceChart.macdHistogramName], isA<ColumnSeries<MacdPoint, DateTime>>());
      expect(find.text('RSI 14'), findsOneWidget);
      expect(find.text('MACD 12 26 9'), findsOneWidget);
    });

    testWidgets('no indicator selected = the price series only', (tester) async {
      final main = await pumpChart(tester, const {});
      expect(main.series, hasLength(1));
    });
  });
}
