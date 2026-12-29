import 'package:flutter/foundation.dart';

import '../../../core/widgets/direction_badge.dart';
import '../../signals/models/ai_setup.dart';

// ═══════════════════════════════════════════════════════════
// B10: "I took this trade" + "AI trades I took" (backend/app/schemas/ai.py:
// `TakeRead`, `AITradeRead`). سجل شخصي بس: ولا شي بيروح لوسيط، ولا صفقة حقيقية.
// كل قيمة من الخادم كما هي؛ يلي ما وصل = null (والسطر بينخفى).
// ═══════════════════════════════════════════════════════════

/// صفقة أخدها المستخدم (`TakeRead`)
@immutable
final class AiTake {
  const AiTake({
    required this.setupId,
    required this.takenAt,
    this.lots,
    this.riskAmount,
    this.entryPrice,
    this.closedAt,
    this.realizedR,
    this.pnl,
    this.closeReason,
  });

  final String setupId;
  final DateTime takenAt;

  /// اللوتات (null = ما في حجم محفوظ)
  final double? lots;

  /// المبلغ المعرّض عند الوقف (بعملة الحساب)
  final double? riskAmount;

  /// سعر الدخول يلي كتبه المستخدم (null = سعر الـ setup)
  final double? entryPrice;
  final DateTime? closedAt;
  final double? realizedR;

  /// `realized_r × risk_amount` (بعملة الحساب)
  final double? pnl;
  final String? closeReason;

  @override
  bool operator ==(Object other) =>
      other is AiTake &&
      other.setupId == setupId &&
      other.takenAt == takenAt &&
      other.lots == lots &&
      other.riskAmount == riskAmount &&
      other.entryPrice == entryPrice &&
      other.closedAt == closedAt &&
      other.realizedR == realizedR &&
      other.pnl == pnl &&
      other.closeReason == closeReason;

  @override
  int get hashCode =>
      Object.hash(setupId, takenAt, lots, riskAmount, entryPrice, closedAt, realizedR, pnl, closeReason);
}

/// نتيجة "I took this trade": [created] = 201 (أول مرة)، false = 200 (كانت مسجّلة)
@immutable
final class AiTakeResult {
  const AiTakeResult({required this.take, required this.created});

  final AiTake take;
  final bool created;
}

/// سطر بـ "AI trades I took" (`AITradeRead`): الصفقة + حالة الـ setup هلق
@immutable
final class AiTrade {
  const AiTrade({
    required this.take,
    required this.instrumentId,
    required this.profile,
    required this.direction,
    required this.state,
    this.stateRaw,
    this.entry,
    this.sl,
    this.tp,
    this.exitReason,
  });

  final AiTake take;
  final String instrumentId;
  final String profile;
  final SignalDirection direction;

  /// حالة الـ setup هلق (مش وقت الأخد)
  final AiSetupState state;
  final String? stateRaw;
  final double? entry;
  final double? sl;
  final double? tp;
  final String? exitReason;

  String get setupId => take.setupId;

  /// خلصت: الخادم عبّى النتيجة، أو الـ setup بحالة نهائية
  bool get isClosed => take.closedAt != null || state.isFinal;

  /// للتفاصيل: الـ setup كما بيعرفه السجل (بيطلع فورًا قبل ما يوصل الخادم)
  AiSetup toSetup({String? symbol}) => AiSetup(
        setupId: setupId,
        direction: direction,
        state: state,
        stateRaw: stateRaw,
        symbol: symbol,
        instrumentId: instrumentId,
        entry: entry,
        sl: sl,
        tp: tp,
        realizedR: take.realizedR,
        resolvedAt: take.closedAt,
      );
}

/// صفحة من `GET /me/ai/trades`
@immutable
final class AiTradesPage {
  const AiTradesPage({required this.items, required this.total, required this.nextOffset});

  final List<AiTrade> items;
  final int total;

  /// offset الصفحة الجاية (بيحسب حتى العناصر يلي انرمت)
  final int nextOffset;

  bool get hasMore => nextOffset < total;
}

/// ملخّص الصفقات **المحمّلة بس** (الخادم ما بيبعت ملخّص): العدد، الربح /
/// الخسارة من يلي خلصوا، ومجموع R.
@immutable
final class AiTradesSummary {
  const AiTradesSummary({
    required this.count,
    required this.closed,
    required this.wins,
    required this.losses,
    this.totalR,
  });

  factory AiTradesSummary.of(Iterable<AiTrade> items) {
    var count = 0, closed = 0, wins = 0, losses = 0, withR = 0;
    var sumR = 0.0;
    for (final t in items) {
      count++;
      if (!t.isClosed) continue;
      closed++;
      final r = t.take.realizedR;
      if (r == null) continue;
      withR++;
      sumR += r;
      if (r > 0) wins++;
      if (r < 0) losses++;
    }
    return AiTradesSummary(
      count: count,
      closed: closed,
      wins: wins,
      losses: losses,
      totalR: withR == 0 ? null : sumR,
    );
  }

  final int count;
  final int closed;
  final int wins;
  final int losses;

  /// مجموع R المحقّق (يلي إلهن R بس)؛ null = ولا واحدة خلصت بنتيجة
  final double? totalR;
}
