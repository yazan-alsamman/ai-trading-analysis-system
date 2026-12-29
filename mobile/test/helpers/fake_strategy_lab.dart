import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/markets/models/market_models.dart';
import 'package:trading_app/features/strategy_lab/data/custom_strategies_repository.dart';
import 'package:trading_app/features/strategy_lab/data/strategy_lab_repository.dart';
import 'package:trading_app/features/strategy_lab/models/strategy_lab_models.dart';

import 'fake_custom_strategies.dart';
import 'fake_strategy_signals.dart';

// R7c: مختبر الاستراتيجيات بالذاكرة (ولا شبكة): الكتالوج، الـ preview، الاختبارات
// (حالات متتالية لكل سؤال)، الصفقات، الإلغاء، القائمة + الرصيد.

/// كتالوج بشكل `Strategy.to_dict` (نص الخادم إنجليزي)
List<Map<String, Object?>> serverCatalogJson() => [
      {
        'key': 'ma_crossover',
        'title': 'Moving Average Crossover',
        'description': 'Follows the trend.',
        'category': 'trend',
        'params': [
          {'name': 'fast', 'type': 'int', 'default': 9, 'min': 1, 'max': 500, 'title': 'Fast EMA'},
          {'name': 'slow', 'type': 'int', 'default': 21, 'min': 1, 'max': 500, 'title': 'Slow EMA'},
          {'name': 'adx_min', 'type': 'float', 'default': 0.0, 'min': 0.0, 'max': 100.0, 'title': 'Minimum ADX (0 = off)'},
        ],
        'indicators': [
          {'name': 'ema', 'params': {'length': 9}},
        ],
        'history': 147,
      },
      {
        'key': 'macd_cross',
        'title': 'MACD Signal Cross',
        'description': 'Momentum turning points.',
        'category': 'momentum',
        'params': [
          {'name': 'fast', 'type': 'int', 'default': 12, 'min': 1, 'max': 500, 'title': 'Fast EMA'},
          {'name': 'slow', 'type': 'int', 'default': 26, 'min': 1, 'max': 500, 'title': 'Slow EMA'},
          {'name': 'signal', 'type': 'int', 'default': 9, 'min': 1, 'max': 500, 'title': 'Signal EMA'},
          {'name': 'zero_filter', 'type': 'int', 'default': 0, 'min': 0, 'max': 1, 'title': 'Zero-line filter (0 = off, 1 = on)'},
        ],
        'indicators': [],
        'history': 246,
      },
    ];

/// رد preview: إشارات + علامات + خط مؤشر بأوقات الشموع (آخر شمعة = [lastBar])
Map<String, Object?> previewJson({
  required DateTime lastBar,
  List<(DateTime, String, String)> signals = const [],
  Duration step = const Duration(hours: 1),
}) {
  int s(DateTime t) => t.millisecondsSinceEpoch ~/ 1000;
  return {
    'strategy_key': 'ma_crossover',
    'params': {'fast': 9, 'slow': 21, 'adx_min': 0.0},
    'signals': [
      for (final (t, side, reason) in signals)
        {'time': s(t), 'side': side, 'strength': 0.4, 'price': 2045.3, 'reason': reason, 'details': {}},
    ],
    'markers': [
      for (final (t, side, _) in signals)
        {
          'time': s(t),
          'position': side == 'buy' ? 'belowBar' : 'aboveBar',
          'shape': side == 'buy' ? 'arrowUp' : 'arrowDown',
          'color': '#2196F3',
          'text': '${side.toUpperCase()} 0.40',
        },
    ],
    'indicators': [
      {
        'name': 'ema',
        'params': {'length': 9},
        'placement': 'overlay',
        'outputs': {
          'ema': [
            for (var i = 3; i >= 0; i--) {'time': s(lastBar.subtract(step * i)), 'value': i == 3 ? null : 2040.0 + i},
          ],
        },
      },
    ],
    'bars': 120,
  };
}

Map<String, Object?> backtestJson({
  String id = 'bt-1',
  String status = 'completed',
  int progress = 100,
  String strategyKey = 'ma_crossover',
  String timeframe = '1h',
  Map<String, Object?>? metrics,
  Map<String, Object?>? headline,
  List<(DateTime, double)> equity = const [],
  String? error,
  Map<String, Object?>? config = const {'initial_capital': 10000.0, 'cost_per_unit': 0.25},
}) =>
    {
      'id': id,
      'status': status,
      'progress': progress,
      'instrument': {'id': 'gold-id', 'symbol': 'XAU/USD', 'source': 'fxpro'},
      'timeframe': timeframe,
      'strategy_key': strategyKey,
      'params': {'fast': 9, 'slow': 21, 'adx_min': 0.0},
      'start': '2026-09-14T09:00:00+00:00',
      'end': '2026-12-13T09:00:00+00:00',
      'bars': 1500,
      'error': error,
      'headline': headline,
      'metrics': metrics,
      'created_at': '2026-12-13T09:00:01+00:00',
      'finished_at': status == 'completed' ? '2026-12-13T09:00:06+00:00' : null,
      if (config != null) 'config': config,
      'cost_model': 'fixed_per_unit',
      'cost_per_unit': 0.25,
      'equity': [
        for (final (t, v) in equity) {'time': t.millisecondsSinceEpoch ~/ 1000, 'value': v},
      ],
      'drawdown': <Object>[],
      'markers': <Object>[],
    };

const fullMetrics = <String, Object?>{
  'total_return_pct': 12.3,
  'max_drawdown_pct': -8.1,
  'trades': 47,
  'win_rate_pct': 38.3,
  'profit_factor': 1.4,
  'expectancy': 26.1,
  'initial_capital': 10000.0,
};

Map<String, Object?> tradeJson(int n, {bool long = true, double net = 12.5}) => {
      'number': n,
      'side': long ? 'long' : 'short',
      'entry_time': '2026-12-0${(n % 9) + 1}T10:00:00+00:00',
      'entry_price': 2040.5,
      'exit_time': '2026-12-0${(n % 9) + 1}T14:00:00+00:00',
      'exit_price': 2045.25,
      'quantity': 4.9,
      'gross_pnl': net + 1.2,
      'fees': 1.2,
      'net_pnl': net,
      'return_pct': net / 10,
      'bars_held': 4,
      'entry_reason': 'ema_cross_up',
      'exit_reason': 'opposite_signal',
    };

class FakeStrategyLabRepository implements StrategyLabRepository {
  FakeStrategyLabRepository({
    List<Map<String, Object?>>? catalogJson,
    this.catalogError,
    this.previewReply,
    this.previewError,
    Map<String, List<Map<String, Object?>>>? runs,
    List<Map<String, Object?>>? list,
    this.quota,
    this.createError,
    this.tradesTotal = 3,
  })  : catalogJson = catalogJson ?? serverCatalogJson(),
        runs = runs ?? {},
        list = list ?? [];

  final List<Map<String, Object?>> catalogJson;
  Object? catalogError;
  Map<String, Object?>? previewReply;
  Object? previewError;

  /// id → حالات متتالية (كل GET بياخد التالية، والأخيرة بتضل)
  final Map<String, List<Map<String, Object?>>> runs;
  final List<Map<String, Object?>> list;
  Map<String, Object?>? quota;
  Object? createError;
  int tradesTotal;

  final List<String> calls = [];
  final List<BacktestRequest> created = [];
  final List<({String key, Map<String, num> params, Timeframe timeframe, DateTime? end, int limit})> previews = [];
  final Map<String, int> _reads = {};
  final Set<String> cancelled = {};

  /// الـ id يلي بيرجعو الإنشاء الجاي
  String nextId = 'bt-1';

  int reads(String id) => _reads[id] ?? 0;

  @override
  Future<List<StrategyInfo>> catalog() async {
    calls.add('catalog');
    if (catalogError case final e?) throw e;
    return [
      for (final j in catalogJson)
        if (StrategyInfo.fromJson(Json(j)) case final s?) s,
    ];
  }

  @override
  Future<StrategyPreview> preview(
    String key, {
    required String instrumentId,
    required Timeframe timeframe,
    required Map<String, num> params,
    DateTime? end,
    int limit = kSignalWindow,
  }) async {
    calls.add('preview');
    previews.add((key: key, params: params, timeframe: timeframe, end: end, limit: limit));
    if (previewError case final e?) throw e;
    return StrategyPreview.fromJson(previewReply ?? const {'signals': [], 'markers': [], 'indicators': []});
  }

  @override
  Future<String> createBacktest(BacktestRequest request) async {
    calls.add('create');
    if (createError case final e?) throw e;
    created.add(request);
    runs.putIfAbsent(nextId, () => [backtestJson(id: nextId, status: 'queued', progress: 0)]);
    return nextId;
  }

  @override
  Future<BacktestRun> backtest(String id) async {
    calls.add('get:$id');
    final n = _reads[id] ?? 0;
    _reads[id] = n + 1;
    if (cancelled.contains(id)) return BacktestRun.fromJson(backtestJson(id: id, status: 'cancelled', progress: 30))!;
    final states = runs[id];
    if (states == null || states.isEmpty) throw const ApiException(ApiErrorKind.notFound);
    return BacktestRun.fromJson(states[n < states.length ? n : states.length - 1])!;
  }

  @override
  Future<BacktestTradesPage> trades(String id, {int offset = 0, int limit = kBacktestTradesPage}) async {
    calls.add('trades:$offset');
    final end = (offset + limit).clamp(0, tradesTotal);
    return BacktestTradesPage(
      items: [
        for (var i = offset; i < end; i++)
          if (BacktestTrade.fromJson(Json(tradeJson(i + 1, long: i.isEven, net: i.isEven ? 12.5 : -4.75))) case final t?) t,
      ],
      total: tradesTotal,
    );
  }

  @override
  Future<void> cancelBacktest(String id) async {
    calls.add('cancel:$id');
    cancelled.add(id);
  }

  @override
  Future<BacktestList> backtests({String? instrumentId, int limit = kPastBacktestsShown}) async {
    calls.add('list');
    return BacktestList.fromJson({'items': list, 'total': list.length, 'limit': limit, 'offset': 0, if (quota != null) 'quota': quota});
  }
}

/// override المستودع (R7d: + استراتيجياتي بالذاكرة، فاضية افتراضيًا)
/// MOBILE-07: [live] = خادم التفعيلات / الإشارات (افتراضيًا فاضي: قسم "الإشارات الحية"
/// بالمختبر ما بيوصل للشبكة أبدًا)
List<Override> strategyLabOverrides(
  FakeStrategyLabRepository repo, {
  FakeCustomStrategiesRepository? custom,
  FakeStrategySignalsServer? live,
}) =>
    [
      strategyLabRepositoryProvider.overrideWithValue(repo),
      customStrategiesRepositoryProvider.overrideWithValue(custom ?? FakeCustomStrategiesRepository()),
      ...strategySignalsOverrides(live ?? FakeStrategySignalsServer()),
    ];
