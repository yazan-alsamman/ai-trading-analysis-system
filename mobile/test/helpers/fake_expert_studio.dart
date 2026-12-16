// R6c: fakes for the expert's own data (`GET /me/plans`) and the expert
// signals feed (`GET /experts/{id}/signals`). Rows have the server shape and
// pass through the real parsers. Never the real network.

import 'dart:async';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_page.dart';
import 'package:trading_app/features/community/data/expert_signals_repository.dart';
import 'package:trading_app/features/community/data/expert_studio_repository.dart';
import 'package:trading_app/features/community/data/experts_repository.dart';
import 'package:trading_app/features/community/models/expert_plan.dart';
import 'package:trading_app/features/community/models/expert_signal.dart';

/// `GET /me/plans`
class FakeExpertStudioRepository implements ExpertStudioRepository {
  FakeExpertStudioRepository({List<Map<String, Object?>>? rows}) : rows = [...?rows];

  final List<Map<String, Object?>> rows;
  int calls = 0;
  Object? failNext;

  @override
  Future<List<ExpertPlan>> myPlans() async {
    calls++;
    if (failNext case final e?) {
      failNext = null;
      throw e;
    }
    return [
      for (final r in rows)
        if (expertPlanFromJson(Json(r), includeInactive: true) case final p?) p,
    ]..sort((a, b) => a.price.compareTo(b.price));
  }
}

/// One item of `GET /experts/{id}/signals`
Map<String, Object?> fakeExpertSignalRow({
  required String id,
  String symbol = 'XAU/USD',
  String side = 'buy',
  double strength = 0.8,
  String price = '2650.40',
  DateTime? at,
  String reason = 'Breakout above the range high',
  Map<String, Object?>? plan,
  String timeframe = '1h',
}) =>
    {
      'id': id,
      'instrument': {'id': 'inst-$symbol', 'symbol': symbol},
      'timeframe': timeframe,
      'strategy_key': 'custom:abc',
      'strategy_name': 'Range breakout',
      'side': side,
      'strength': strength,
      'price': price,
      'reason': reason,
      'bar_time': (at ?? DateTime.utc(2026, 12, 11, 9)).toIso8601String(),
      'plan': plan,
    };

/// A plan with entry / stop / two targets / risk (docs/risk-management.md)
Map<String, Object?> fakeExpertSignalPlan() => {
      'side': 'long',
      'entry_ref': 2650.4,
      'stop': 2640.0,
      'targets': [
        {'price': 2660.8, 'r': 1.0, 'close_pct': 50.0},
        {'price': 2671.2, 'r': 2.0, 'close_pct': 50.0},
      ],
      'quantity': 1.2,
      'notional': 3180.48,
      'risk_amount': 100.0,
      'risk_pct': 1.0,
      'rr': 1.0,
      'invalid_reason': null,
    };

/// The signals feed in memory, paged like the server; [locked] = 403
class FakeExpertSignalsRepository implements ExpertSignalsRepository {
  FakeExpertSignalsRepository({List<Map<String, Object?>>? rows, this.pageSize = 20}) : rows = [...?rows];

  final List<Map<String, Object?>> rows;
  final int pageSize;
  bool locked = false;
  Object? failNext;
  Completer<void>? gate;
  final List<(String, int)> calls = [];

  @override
  Future<ApiPage<ExpertSignal>> page(String expertId, {required int offset}) async {
    calls.add((expertId, offset));
    if (gate case final g?) await g.future;
    if (locked) throw const ExpertSignalsLockedException();
    if (failNext case final e?) {
      failNext = null;
      throw e;
    }
    final items = rows.skip(offset).take(pageSize).toList();
    return ApiPage.fromJson(
      {'items': items, 'total': rows.length, 'limit': pageSize, 'offset': offset},
      expertSignalFromJson,
    )!;
  }
}
