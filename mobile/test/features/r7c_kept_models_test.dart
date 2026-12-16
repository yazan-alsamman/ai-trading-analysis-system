// G1: موديلات KEEP-FOR-R7C (حساب صافي، ما بتعتمد على المحاكاة): طلب Backtest،
// فتراته، تقليل نقاط المنحنى، الاستراتيجية المحفوظة وطرق التحليل. الاختبارات
// انتقلت من ملفات الميزات المحذوفة (backtest_test، backtest_periods_test،
// strategy_method_test) بلا تغيير بمعناها؛ الأدوات صارت الذهب بس.

import 'dart:convert';
import 'dart:math' as math;

import 'package:flutter_test/flutter_test.dart';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/features/backtest/models/backtest.dart';
import 'package:trading_app/features/markets/models/instrument_catalog.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/signals/models/analysis_method.dart';
import 'package:trading_app/features/signals/models/signal_profile.dart';

const longPeriods = [BacktestPeriod.y2, BacktestPeriod.y3, BacktestPeriod.y5];

BacktestRequest saved(BacktestPeriod period) =>
    BacktestRequest.from(SignalProfile.defaults, symbols: SignalProfile.defaults.symbols, period: period);

/// [n] نقطة بمنحنى متعرّج حتمي، القاع والقمة بالنص
List<EquityPoint> zigzag(int n) => [
      for (var i = 0; i < n; i++)
        EquityPoint(
          time: DateTime.utc(2020).add(Duration(days: i)),
          r: i == 0
              ? 0
              : i == n ~/ 3
                  ? -40
                  : i == 2 * n ~/ 3
                      ? 55
                      : 10 * math.sin(i / 17) + (i % 7) - 3,
          signals: i,
        ),
    ];

void main() {
  group('BacktestRequest (R7C)', () {
    test('the API window accepts 730, 1095 and 1825 days', () {
      expect([for (final p in longPeriods) p.days], [730, 1095, 1825]);
      for (final p in longPeriods) {
        expect(BacktestPeriod.fromDays(p.days), p);
        expect(saved(p).toJson()['window_days'], p.days);
        expect(p.isMultiYear, isTrue);
      }
      expect(BacktestPeriod.y1.isMultiYear, isFalse);
    });

    test('the request body lists symbols and timeframes in product order', () {
      final body = BacktestRequest.from(
        SignalProfile.defaults,
        symbols: const {kGoldSymbol},
        period: BacktestPeriod.y1,
      ).toJson();
      expect(body['symbols'], [kGoldSymbol]);
      expect(body['timeframes'], ['15m', '1h', '4h']);
      expect(body['directions'], ['long', 'short']);
      expect(body['min_probability'], 0.6);
      expect(body['min_risk_reward'], 1.5);
      expect(body['window_days'], 365);
    });
  });

  group('downsampleEquity (R7C)', () {
    test('short curves are kept as they are', () {
      final points = zigzag(kMaxChartPoints);
      expect(identical(downsampleEquity(points), points), isTrue);
    });

    for (final n in [kMaxChartPoints + 1, 731, 1826, 5000]) {
      test('$n points: at most $kMaxChartPoints, first, last, min and max kept, in time order', () {
        final points = zigzag(n);
        final kept = downsampleEquity(points);
        expect(kept.length, lessThanOrEqualTo(kMaxChartPoints));
        expect(kept.first, same(points.first));
        expect(kept.last, same(points.last));
        final low = points.reduce((a, b) => b.r < a.r ? b : a);
        final high = points.reduce((a, b) => b.r > a.r ? b : a);
        expect(kept, contains(same(low)));
        expect(kept, contains(same(high)));
        for (var i = 1; i < kept.length; i++) {
          expect(kept[i].time.isAfter(kept[i - 1].time), isTrue);
        }
        for (final p in kept) {
          expect(points, contains(same(p)));
        }
      });
    }
  });

  group('SignalProfile + AnalysisMethod (R7C)', () {
    test('the default strategy = MA Crossover + every product instrument (gold) + the existing filters', () {
      final d = SignalProfile.defaults;
      expect(AnalysisMethod.defaultId, AnalysisMethod.maCrossoverId);
      expect(d.methodId, AnalysisMethod.maCrossoverId);
      expect(d.toJson()['method_id'], 'ma_crossover');
      expect(d.symbols, kProductSymbols.toSet());
      expect(d.symbols, {kGoldSymbol});
      expect(d.minProbability, 0.6);
      expect(d.minRiskReward, 1.5);
      expect(d.isValid, isTrue);
    });

    for (final id in AnalysisMethod.knownIds) {
      test('round trip keeps the method ($id) and the filters', () {
        final p = SignalProfile.defaults.copyWith(methodId: id, symbols: {kGoldSymbol}, minProbability: 0.7);
        final back = SignalProfile.fromJson(Json(jsonDecode(jsonEncode(p.toJson())) as Map<String, Object?>));
        expect(back, p);
        expect(back.methodId, id);
        expect(p.toJson()['method_id'], id);
      });
    }
  });
}
