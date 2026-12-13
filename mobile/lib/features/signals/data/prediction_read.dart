import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';

// G1: `PredictionRead` (source=ai) parser, moved from the deleted AI insights
// feature; the real AI setup history reads it (`ai_setups_repository.dart`).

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
