import 'dart:math' as math;

import 'package:flutter/foundation.dart';

import '../../risk/models/position_size.dart';
import 'paper_models.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-PAPER: قواعد تذكرة الأمر - **نفس فحوص الخادم** (app/paper/service.py):
//   اللوتات: min / step / max الأداة (الافتراضي 0.01 / 0.01 / 100)
//   الحد والإيقاف `check_trigger`: حد شراء تحت السعر، إيقاف شراء فوقه (والبيع
//   العكس)، والسعر نفسه مرفوض
//   الوقف والهدف `check_levels` على سعر الدخول (السوق = السعر الحالي)
//   الهامش = الدخول × اللوتات × حجم العقد × max(1 / الرافعة، margin_rate)
// منفحص قبل الإرسال حتى الخطأ يطلع بمكانه؛ الخادم بيضل الحكم (السعر بيتحرّك).
// ═══════════════════════════════════════════════════════════

/// حدود اللوتات (الخادم: الأداة أو 0.01 / 0.01 / 100)
@immutable
final class PaperLotRules {
  const PaperLotRules({this.min = 0.01, this.step = 0.01, this.max = 100});

  static PaperLotRules of(ContractSpec? spec) => PaperLotRules(
        min: spec?.minLot ?? 0.01,
        step: spec?.lotStep ?? 0.01,
        max: spec?.maxLot ?? 100,
      );

  final double min;
  final double step;
  final double max;

  /// زر + / −: خطوة وحدة، بين الحدّين، على مضاعف الـ step
  double nudge(double? lots, {required bool up}) {
    final base = lots == null ? min : roundLotsToStep(lots, step);
    final next = roundLotsToStep(base + (up ? step : -step), step);
    return math.min(max, math.max(min, next));
  }
}

/// أول مشكلة بالتذكرة (الترتيب = ترتيب الحقول)
enum PaperTicketIssue {
  lotsMissing,
  lotsOutOfRange,
  lotsStep,
  priceMissing,

  /// حد / إيقاف على الجهة الغلط من السعر
  priceWrongSide,

  /// ما في سعر حالي نقارن فيه (السوق: لازم سعر)
  noPrice,
  stopLossWrongSide,
  takeProfitWrongSide,
}

/// جسم `PaperOrderCreate`
@immutable
final class PaperOrderDraft {
  const PaperOrderDraft({
    required this.instrumentId,
    required this.side,
    required this.type,
    required this.lots,
    this.price,
    this.stopLoss,
    this.takeProfit,
  });

  final String instrumentId;
  final PaperSide side;
  final PaperOrderType type;
  final double lots;
  final double? price;
  final double? stopLoss;
  final double? takeProfit;

  /// سعر الدخول المتوقّع: السوق = [reference]، الحد / الإيقاف = سعره
  double? entry(double? reference) => type.pending ? price : reference;

  Map<String, Object?> toJson() => {
        'instrument_id': instrumentId,
        'side': side.apiValue,
        'type': type.apiValue,
        'lots': lots,
        // السوق ما إلو سعر (الخادم بيرفض)
        if (type.pending) 'price': price,
        if (stopLoss != null) 'stop_loss': stopLoss,
        if (takeProfit != null) 'take_profit': takeProfit,
      };
}

/// الحد والإيقاف: السعر لازم يكون فوق [reference]؟ (`check_trigger`)
bool paperTriggerWantsAbove(PaperSide side, PaperOrderType type) =>
    (type == PaperOrderType.limit && side == PaperSide.sell) || (type == PaperOrderType.stop && side == PaperSide.buy);

bool _close(double a, double b) => (a - b).abs() <= 1e-9 * math.max(a.abs(), b.abs());

/// null = التذكرة صالحة. [reference] = السعر الحالي (null = ما في سعر).
PaperTicketIssue? checkPaperTicket({
  required PaperLotRules rules,
  required PaperSide side,
  required PaperOrderType type,
  required double? lots,
  required double? price,
  required double? stopLoss,
  required double? takeProfit,
  required double? reference,
}) {
  const eps = 1e-9;
  if (lots == null || !(lots > 0)) return PaperTicketIssue.lotsMissing;
  if (lots < rules.min - eps || lots > rules.max + eps) return PaperTicketIssue.lotsOutOfRange;
  if (!isLotStepMultiple(lots, rules.step)) return PaperTicketIssue.lotsStep;
  if (type.pending) {
    if (price == null || !(price > 0)) return PaperTicketIssue.priceMissing;
    if (reference != null) {
      final above = price > reference;
      if (above != paperTriggerWantsAbove(side, type) || _close(price, reference)) return PaperTicketIssue.priceWrongSide;
    }
  } else if (reference == null) {
    return PaperTicketIssue.noPrice;
  }
  final entry = type.pending ? price! : reference!;
  final buy = side == PaperSide.buy;
  if (stopLoss != null && (buy ? stopLoss >= entry : stopLoss <= entry)) return PaperTicketIssue.stopLossWrongSide;
  if (takeProfit != null && (buy ? takeProfit <= entry : takeProfit >= entry)) return PaperTicketIssue.takeProfitWrongSide;
  return null;
}

/// الهامش المطلوب (`margin_for`). null = ما في مواصفات / سعر.
double? paperMarginPreview({required ContractSpec? spec, required double? entry, required double? lots, required int leverage}) {
  if (spec == null || entry == null || lots == null || !(entry > 0) || !(lots > 0)) return null;
  final rate = math.max(1.0 / math.max(leverage, 1), spec.marginRate ?? 0.0);
  return entry * lots * spec.contractSize * rate;
}

/// المحفظة بالأسعار الحية: الربح المفتوح والحقوق والهامش الحر ونسبته والعائد
/// وربح اليوم. [livePnl] لكل صفقة: الحي إذا في سعر أحدث من آخر تحميل، وإلا
/// رقم الخادم (هو الحقيقة بعد كل تحديث).
@immutable
final class PaperLiveSummary {
  const PaperLiveSummary({
    required this.unrealizedPnl,
    required this.equity,
    required this.freeMargin,
    required this.marginLevelPct,
    required this.returnPct,
    required this.todayPnl,
  });

  final double unrealizedPnl;
  final double equity;
  final double freeMargin;
  final double? marginLevelPct;
  final double returnPct;
  final double todayPnl;

  static PaperLiveSummary of(PaperAccount account, Iterable<double?> livePnl) {
    var unrealized = 0.0;
    var missing = false;
    for (final pnl in livePnl) {
      if (pnl == null) {
        missing = true;
      } else {
        unrealized += pnl;
      }
    }
    // صفقة بلا رقم أبدًا: رقم الخادم كله (ما منخلط)
    if (missing) unrealized = account.unrealizedPnl;
    final equity = account.balance + unrealized;
    return PaperLiveSummary(
      unrealizedPnl: unrealized,
      equity: equity,
      freeMargin: equity - account.marginUsed,
      marginLevelPct: account.marginUsed > 0 ? equity / account.marginUsed * 100 : null,
      returnPct: (equity - account.initialBalance) / account.initialBalance * 100,
      todayPnl: account.todayPnl - account.unrealizedPnl + unrealized,
    );
  }
}
