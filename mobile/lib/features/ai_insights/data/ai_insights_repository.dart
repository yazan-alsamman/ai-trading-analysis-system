import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_config.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../markets/data/api_market_data_repository.dart';
import '../../markets/data/market_providers.dart';

// ═══════════════════════════════════════════════════════════
// AI insights - مخرجات محرّك الـ AI بالخادم (USE_REAL_API فيها insights)
// ═══════════════════════════════════════════════════════════
//
// - النطاق اليومي المعتاد: `GET /ai/volatility/today?instrument_id=`
// - الـ rule-based setups: `GET /predictions?source=ai` (نتيجة كل setup بس)
// - إشارات TRIAD: `GET /triad/setups/open` و `/triad/setups/closed`
//
// قواعد فادي للتسميات: "rule-based setups" بدون نسبة نجاح ولا score، والنطاق
// "typical range" (مش أعلى/أدنى متوقع)، والقيم بتنعرض متل ما بيبعتها الخادم.

/// p20 / p50 / p80
@immutable
final class Quantiles {
  const Quantiles({this.p20, this.p50, this.p80});

  final double? p20;
  final double? p50;
  final double? p80;

  static Quantiles? fromJson(Json? json) => json == null
      ? null
      : Quantiles(p20: json.number('p20'), p50: json.number('p50'), p80: json.number('p80'));
}

/// بطاقة اليوم (`VolatilityToday`)
@immutable
final class TypicalRange {
  const TypicalRange({
    required this.day,
    required this.status,
    this.reason,
    this.model,
    this.movePct,
    this.rangePct,
    this.rangeUsd,
    this.levelLabelEn,
    this.levelLabelAr,
    this.createdAt,
  });

  final String day;

  /// ok، أو pending
  final String status;

  /// pending: before_window / weekend / not_received
  final String? reason;
  final String? model;
  final double? movePct;
  final Quantiles? rangePct;
  final Quantiles? rangeUsd;
  final String? levelLabelEn;
  final String? levelLabelAr;
  final DateTime? createdAt;

  bool get published => status == 'ok';

  static TypicalRange? fromJson(Json? json) {
    final day = json?.string('day');
    final status = json?.string('status');
    if (json == null || day == null || status == null) return null;
    final label = json.object('level_label');
    return TypicalRange(
      day: day,
      status: status,
      reason: json.string('reason'),
      model: json.string('model'),
      movePct: json.number('expected_move_pct'),
      rangePct: Quantiles.fromJson(json.object('range_pct')),
      rangeUsd: Quantiles.fromJson(json.object('range_usd')),
      levelLabelEn: label?.string('en'),
      levelLabelAr: label?.string('ar'),
      createdAt: json.dateTime('created_at'),
    );
  }
}

/// setup واحد من المحرّك (`PredictionRead` بـ source=ai)
@immutable
final class RuleBasedSetup {
  const RuleBasedSetup({
    required this.id,
    required this.symbol,
    required this.timeframe,
    required this.direction,
    required this.generatedAt,
    required this.outcome,
    this.resolvedAt,
    this.source,
    this.instrumentId,
    this.probability,
    this.riskReward,
    this.realizedR,
  });

  final String id;
  final String symbol;
  final String timeframe;

  /// buy / sell
  final String direction;
  final DateTime generatedAt;

  /// open / tp_hit / sl_hit / expired
  final String outcome;
  final DateTime? resolvedAt;

  /// R7a: باقي حقول `PredictionRead` (شاشة Signals بتقراها من هون كمان)
  /// `ai` / `strategy`
  final String? source;
  final String? instrumentId;

  /// 0..1 (null بـ v1)
  final double? probability;

  /// `r_multiple` تبع الـ setup
  final double? riskReward;
  final double? realizedR;

  static RuleBasedSetup? fromJson(Json json) {
    final id = json.string('id');
    final symbol = json.string('symbol');
    final timeframe = json.string('timeframe');
    final direction = json.string('direction');
    final generatedAt = json.dateTime('generated_at');
    final outcome = json.string('outcome');
    if (id == null || symbol == null || timeframe == null || direction == null || generatedAt == null || outcome == null) {
      return null;
    }
    return RuleBasedSetup(
      id: id,
      symbol: symbol,
      timeframe: timeframe,
      direction: direction,
      generatedAt: generatedAt,
      outcome: outcome,
      resolvedAt: json.dateTime('resolved_at'),
      source: json.string('source'),
      instrumentId: json.string('instrument_id'),
      probability: json.number('probability'),
      riskReward: json.number('risk_reward'),
      realizedR: json.number('realized_r'),
    );
  }
}

/// إشارة TRIAD (`TriadSetupRead`): حالتها وآخر بيانات كل حدث
@immutable
final class TriadSignal {
  const TriadSignal({
    required this.setupId,
    required this.brain,
    required this.symbol,
    required this.state,
    required this.expired,
    required this.lastTs,
    this.side,
    this.refPrice,
    this.slDist,
    this.entryPrice,
    this.exitReason,
    this.r,
  });

  final String setupId;
  final String brain;
  final String symbol;

  /// signalled / open / skipped / closed
  final String state;
  final bool expired;
  final DateTime lastTs;

  /// buy / sell
  final String? side;
  final double? refPrice;
  final double? slDist;
  final double? entryPrice;

  /// sl / tp / time / manual
  final String? exitReason;
  final double? r;

  static TriadSignal? fromJson(Json json) {
    final id = json.string('setup_id');
    final brain = json.string('brain');
    final symbol = json.string('symbol');
    final state = json.string('state');
    final lastTs = json.dateTime('last_ts');
    if (id == null || brain == null || symbol == null || state == null || lastTs == null) return null;
    final signal = json.object('signal');
    final opened = json.object('opened');
    final closed = json.object('closed');
    return TriadSignal(
      setupId: id,
      brain: brain,
      symbol: symbol,
      state: state,
      expired: json.boolean('expired') ?? false,
      lastTs: lastTs,
      side: signal?.string('side') ?? opened?.string('side') ?? json.object('skipped')?.string('side'),
      refPrice: signal?.number('ref_price'),
      slDist: signal?.number('sl_dist'),
      entryPrice: opened?.number('entry_price'),
      exitReason: closed?.string('exit_reason'),
      r: closed?.number('r'),
    );
  }
}

/// إشارات TRIAD: المفتوحة + آخر المسكّرة + نص التنبيه من الخادم
@immutable
final class TriadBoard {
  const TriadBoard({required this.open, required this.closed, this.advisory});

  final List<TriadSignal> open;
  final List<TriadSignal> closed;
  final String? advisory;

  bool get isEmpty => open.isEmpty && closed.isEmpty;
}

abstract interface class AiInsightsRepository {
  bool get isSimulated;

  /// النطاق المعتاد لليوم لـ [symbol] (null = الأداة مش موجودة بالخادم)
  Future<TypicalRange?> typicalRange(String symbol);

  /// آخر الـ setups من المحرّك (الأحدث أول)
  Future<List<RuleBasedSetup>> ruleBasedSetups({int limit = 30});

  Future<TriadBoard> triad({int limit = 20});
}

final class ApiAiInsightsRepository implements AiInsightsRepository {
  ApiAiInsightsRepository(this._client, this._instruments);

  final ApiClient _client;
  final InstrumentIndex _instruments;

  @override
  bool get isSimulated => false;

  @override
  Future<TypicalRange?> typicalRange(String symbol) async {
    final instrument = (await _instruments.load())[symbol];
    if (instrument == null) return null;
    return _client.get<TypicalRange>(
      '/ai/volatility/today',
      query: {'instrument_id': instrument.id},
      decode: (raw) =>
          TypicalRange.fromJson(Json.from(raw)) ??
          (throw const ApiException(ApiErrorKind.server, message: 'Volatility response not readable')),
    );
  }

  @override
  Future<List<RuleBasedSetup>> ruleBasedSetups({int limit = 30}) => _client.get<List<RuleBasedSetup>>(
        '/predictions',
        query: {'source': 'ai', 'limit': limit},
        decode: (raw) => mapValid(Json.from(raw)?.objects('items') ?? const <Json>[], RuleBasedSetup.fromJson),
      );

  @override
  Future<TriadBoard> triad({int limit = 20}) async {
    final results = await Future.wait([
      _client.get<Json>('/triad/setups/open', query: {'limit': limit}, decode: (raw) => Json.from(raw) ?? const Json({})),
      _client.get<Json>('/triad/setups/closed', query: {'limit': limit}, decode: (raw) => Json.from(raw) ?? const Json({})),
    ]);
    final (open, closed) = (results[0], results[1]);
    return TriadBoard(
      open: mapValid(open.objects('items'), TriadSignal.fromJson),
      closed: mapValid(closed.objects('items'), TriadSignal.fromJson),
      advisory: closed.string('advisory'),
    );
  }
}

/// بيانات عرض ثابتة (بدون الخادم) - الشاشة بتبيّن شارة "Simulated"
final class SimulatedAiInsightsRepository implements AiInsightsRepository {
  SimulatedAiInsightsRepository({DateTime Function()? clock}) : _clock = clock ?? DateTime.now;

  final DateTime Function() _clock;

  @override
  bool get isSimulated => true;

  @override
  Future<TypicalRange?> typicalRange(String symbol) async {
    final now = _clock().toUtc();
    final day = '${now.year}-${now.month.toString().padLeft(2, '0')}-${now.day.toString().padLeft(2, '0')}';
    final gold = symbol == 'XAU/USD';
    return TypicalRange(
      day: day,
      status: 'ok',
      model: 'demo',
      movePct: gold ? 1.1 : 0.55,
      rangePct: gold ? const Quantiles(p20: 0.8, p50: 1.1, p80: 1.5) : const Quantiles(p20: 0.4, p50: 0.55, p80: 0.75),
      rangeUsd: gold ? const Quantiles(p20: 21, p50: 29, p80: 40) : null,
      levelLabelEn: 'normal',
      levelLabelAr: 'عادي',
      createdAt: now,
    );
  }

  @override
  Future<List<RuleBasedSetup>> ruleBasedSetups({int limit = 30}) async {
    final now = _clock().toUtc();
    return [
      RuleBasedSetup(id: 'ai:demo-1', symbol: 'XAU/USD', timeframe: '15m', direction: 'buy', generatedAt: now.subtract(const Duration(hours: 2)), outcome: 'open'),
      RuleBasedSetup(id: 'ai:demo-2', symbol: 'XAU/USD', timeframe: '15m', direction: 'sell', generatedAt: now.subtract(const Duration(hours: 9)), outcome: 'sl_hit', resolvedAt: now.subtract(const Duration(hours: 7))),
      RuleBasedSetup(id: 'ai:demo-3', symbol: 'EUR/USD', timeframe: '15m', direction: 'buy', generatedAt: now.subtract(const Duration(days: 1)), outcome: 'tp_hit', resolvedAt: now.subtract(const Duration(hours: 20))),
    ];
  }

  @override
  Future<TriadBoard> triad({int limit = 20}) async {
    final now = _clock().toUtc();
    return TriadBoard(
      open: [
        TriadSignal(setupId: 'demo-a', brain: 'gold', symbol: 'XAUUSD', state: 'open', expired: false, lastTs: now.subtract(const Duration(minutes: 40)), side: 'buy', refPrice: 2650.4, slDist: 6.2, entryPrice: 2650.9),
      ],
      closed: [
        TriadSignal(setupId: 'demo-b', brain: 'gold', symbol: 'XAUUSD', state: 'closed', expired: false, lastTs: now.subtract(const Duration(hours: 5)), side: 'sell', refPrice: 2661.0, slDist: 5.8, entryPrice: 2660.7, exitReason: 'tp', r: 1.4),
      ],
      advisory: 'TRIAD forward test on a demo account. Advisory only, not financial advice.',
    );
  }
}

final aiInsightsRepositoryProvider = Provider<AiInsightsRepository>(
  (ref) => apiSource(
    ref,
    ApiFeature.insights,
    simulated: () => SimulatedAiInsightsRepository(),
    real: () => ApiAiInsightsRepository(ref.watch(apiClientProvider), ref.watch(instrumentIndexProvider)),
  ),
);

/// الأداة المختارة لبطاقة النطاق (الذهب افتراضيًا)
final typicalRangeSymbolProvider = StateProvider.autoDispose<String>((ref) => 'XAU/USD');

final typicalRangeProvider = FutureProvider.autoDispose.family<TypicalRange?, String>(
  (ref, symbol) => ref.watch(aiInsightsRepositoryProvider).typicalRange(symbol),
);

final ruleBasedSetupsProvider = FutureProvider.autoDispose<List<RuleBasedSetup>>(
  (ref) => ref.watch(aiInsightsRepositoryProvider).ruleBasedSetups(),
);

final triadBoardProvider = FutureProvider.autoDispose<TriadBoard>(
  (ref) => ref.watch(aiInsightsRepositoryProvider).triad(),
);
