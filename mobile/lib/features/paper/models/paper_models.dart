import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-PAPER: حساب التدريب (docs/paper-trading.md، backend/app/schemas/paper.py)
// ═══════════════════════════════════════════════════════════
//
// حساب افتراضي دائم بدولارات افتراضية على أسعار حية: ما في وسيط ولا أموال
// حقيقية. الملخّص `PaperAccountRead`، الأوامر `PaperOrderRead`، الصفقات
// `PaperPositionRead`. عنصر ناقص الحقول الأساسية بينرمى بهدوء (متل باقي الـ DTOs).

enum PaperSide {
  buy,
  sell;

  String get apiValue => name;

  /// شراء = +1، بيع = −1 (إشارة الربح)
  int get sign => this == buy ? 1 : -1;

  static PaperSide? fromApi(String? v) => switch (v) {
        'buy' => buy,
        'sell' => sell,
        _ => null,
      };
}

enum PaperOrderType {
  market,
  limit,
  stop;

  String get apiValue => name;

  bool get pending => this != market;

  static PaperOrderType? fromApi(String? v) => switch (v) {
        'market' => market,
        'limit' => limit,
        'stop' => stop,
        _ => null,
      };
}

enum PaperOrderStatus {
  pending,
  filled,
  cancelled,
  rejected;

  String get apiValue => name;

  static PaperOrderStatus? fromApi(String? v) => switch (v) {
        'pending' => pending,
        'filled' => filled,
        'cancelled' => cancelled,
        'rejected' => rejected,
        _ => null,
      };
}

/// سبب سكّر الصفقة (`close_reason`)
enum PaperCloseReason {
  manual,
  stopLoss,
  takeProfit,
  reset;

  static PaperCloseReason? fromApi(String? v) => switch (v) {
        'manual' => manual,
        'stop_loss' => stopLoss,
        'take_profit' => takeProfit,
        'reset' => reset,
        _ => null,
      };
}

double? _positive(double? v) => v != null && v.isFinite && v > 0 ? v : null;
double? _finite(double? v) => v != null && v.isFinite ? v : null;

/// `PaperInstrumentRef`
@immutable
final class PaperInstrumentRef {
  const PaperInstrumentRef({required this.id, required this.symbol, this.pricePrecision});

  final String id;
  final String symbol;
  final int? pricePrecision;

  static PaperInstrumentRef? fromJson(Json? json) {
    final id = json?.string('id')?.trim();
    final symbol = json?.string('symbol')?.trim().toUpperCase();
    if (id == null || id.isEmpty || symbol == null || symbol.isEmpty) return null;
    return PaperInstrumentRef(id: id, symbol: symbol, pricePrecision: json!.integer('price_precision'));
  }
}

/// الملخّص (المحفظة): كل المبالغ بـ [currency] (دولارات افتراضية)
@immutable
final class PaperAccount {
  const PaperAccount({
    required this.currency,
    required this.initialBalance,
    required this.balance,
    required this.equity,
    required this.unrealizedPnl,
    required this.realizedPnl,
    required this.marginUsed,
    required this.freeMargin,
    required this.leverage,
    required this.returnPct,
    required this.todayPnl,
    required this.openPositions,
    required this.pendingOrders,
    required this.createdAt,
    this.marginLevelPct,
    this.todayPnlPct,
    this.resetAt,
  });

  final String currency;
  final double initialBalance;

  /// النقد: الرصيد الأولي + الربح المحقّق
  final double balance;

  /// الرصيد + الربح غير المحقّق
  final double equity;
  final double unrealizedPnl;
  final double realizedPnl;
  final double marginUsed;
  final double freeMargin;

  /// null = ما في هامش مستعمل
  final double? marginLevelPct;
  final int leverage;
  final double returnPct;

  /// ربح الصفقات المسكّرة اليوم (UTC) + المفتوح
  final double todayPnl;
  final double? todayPnlPct;
  final int openPositions;
  final int pendingOrders;
  final DateTime createdAt;
  final DateTime? resetAt;

  static PaperAccount? fromJson(Json? json) {
    if (json == null) return null;
    final balance = _finite(json.number('balance'));
    final equity = _finite(json.number('equity'));
    final initial = _positive(json.number('initial_balance'));
    final leverage = json.integer('leverage');
    final createdAt = json.dateTime('created_at');
    if (balance == null || equity == null || initial == null || leverage == null || leverage < 1 || createdAt == null) {
      return null;
    }
    return PaperAccount(
      currency: (json.string('currency') ?? 'USD').trim().toUpperCase(),
      initialBalance: initial,
      balance: balance,
      equity: equity,
      unrealizedPnl: _finite(json.number('unrealized_pnl')) ?? 0,
      realizedPnl: _finite(json.number('realized_pnl')) ?? 0,
      marginUsed: _finite(json.number('margin_used')) ?? 0,
      freeMargin: _finite(json.number('free_margin')) ?? equity,
      marginLevelPct: _finite(json.number('margin_level_pct')),
      leverage: leverage,
      returnPct: _finite(json.number('return_pct')) ?? 0,
      todayPnl: _finite(json.number('today_pnl')) ?? 0,
      todayPnlPct: _finite(json.number('today_pnl_pct')),
      openPositions: json.integer('open_positions') ?? 0,
      pendingOrders: json.integer('pending_orders') ?? 0,
      createdAt: createdAt,
      resetAt: json.dateTime('reset_at'),
    );
  }

  /// ما في صفقة مفتوحة: الرافعة بتتغيّر (الخادم بيطبّقها عالصفقات الجديدة)
  bool get canChangeLeverage => openPositions == 0;
}

@immutable
final class PaperOrder {
  const PaperOrder({
    required this.id,
    required this.side,
    required this.type,
    required this.lots,
    required this.status,
    required this.createdAt,
    this.instrument,
    this.price,
    this.stopLoss,
    this.takeProfit,
    this.rejectReason,
    this.fillPrice,
    this.positionId,
    this.filledAt,
    this.cancelledAt,
  });

  final String id;
  final PaperInstrumentRef? instrument;
  final PaperSide side;
  final PaperOrderType type;
  final double lots;

  /// سعر الحد / الإيقاف (null للسوق)
  final double? price;
  final double? stopLoss;
  final double? takeProfit;
  final PaperOrderStatus status;

  /// نص الخادم (رمز متل `insufficient_margin`)
  final String? rejectReason;
  final double? fillPrice;

  /// أمر السوق المنفّذ: الصفقة الجديدة
  final String? positionId;
  final DateTime createdAt;
  final DateTime? filledAt;
  final DateTime? cancelledAt;

  static PaperOrder? fromJson(Json json) {
    final id = json.string('id')?.trim();
    final side = PaperSide.fromApi(json.string('side'));
    final type = PaperOrderType.fromApi(json.string('type'));
    final status = PaperOrderStatus.fromApi(json.string('status'));
    final lots = _positive(json.number('lots'));
    final createdAt = json.dateTime('created_at');
    if (id == null || id.isEmpty || side == null || type == null || status == null || lots == null || createdAt == null) {
      return null;
    }
    final reason = json.string('reject_reason')?.trim();
    return PaperOrder(
      id: id,
      instrument: PaperInstrumentRef.fromJson(json.object('instrument')),
      side: side,
      type: type,
      lots: lots,
      price: _positive(json.number('price')),
      stopLoss: _positive(json.number('stop_loss')),
      takeProfit: _positive(json.number('take_profit')),
      status: status,
      rejectReason: reason == null || reason.isEmpty ? null : reason,
      fillPrice: _positive(json.number('fill_price')),
      positionId: json.string('position_id')?.trim(),
      createdAt: createdAt,
      filledAt: json.dateTime('filled_at'),
      cancelledAt: json.dateTime('cancelled_at'),
    );
  }
}

@immutable
final class PaperPosition {
  const PaperPosition({
    required this.id,
    required this.side,
    required this.lots,
    required this.contractSize,
    required this.entryPrice,
    required this.margin,
    required this.cost,
    required this.open,
    required this.openedAt,
    this.instrument,
    this.stopLoss,
    this.takeProfit,
    this.currentPrice,
    this.unrealizedPnl,
    this.closedAt,
    this.closePrice,
    this.closeReason,
    this.pnl,
  });

  final String id;
  final PaperInstrumentRef? instrument;
  final PaperSide side;
  final double lots;
  final double contractSize;
  final double entryPrice;
  final double? stopLoss;
  final double? takeProfit;
  final double margin;

  /// كلفة التداول ذهاب وإياب (بتنقص عند السكّر)
  final double cost;
  final bool open;
  final DateTime openedAt;

  /// المفتوحة: آخر إغلاق 1m من الخادم
  final double? currentPrice;
  final double? unrealizedPnl;
  final DateTime? closedAt;
  final double? closePrice;
  final PaperCloseReason? closeReason;

  /// المحقّق بعد الكلفة
  final double? pnl;

  static PaperPosition? fromJson(Json json) {
    final id = json.string('id')?.trim();
    final side = PaperSide.fromApi(json.string('side'));
    final lots = _positive(json.number('lots'));
    final contract = _positive(json.number('contract_size'));
    final entry = _positive(json.number('entry_price'));
    final openedAt = json.dateTime('opened_at');
    final status = json.string('status');
    if (id == null || id.isEmpty || side == null || lots == null || contract == null || entry == null || openedAt == null) {
      return null;
    }
    if (status != 'open' && status != 'closed') return null;
    return PaperPosition(
      id: id,
      instrument: PaperInstrumentRef.fromJson(json.object('instrument')),
      side: side,
      lots: lots,
      contractSize: contract,
      entryPrice: entry,
      stopLoss: _positive(json.number('stop_loss')),
      takeProfit: _positive(json.number('take_profit')),
      margin: _finite(json.number('margin')) ?? 0,
      cost: _finite(json.number('cost')) ?? 0,
      open: status == 'open',
      openedAt: openedAt,
      currentPrice: _positive(json.number('current_price')),
      unrealizedPnl: _finite(json.number('unrealized_pnl')),
      closedAt: json.dateTime('closed_at'),
      closePrice: _positive(json.number('close_price')),
      closeReason: PaperCloseReason.fromApi(json.string('close_reason')),
      pnl: _finite(json.number('pnl')),
    );
  }

  /// الربح غير المحقّق على [price] (نفس معادلة الخادم `gross_pnl`)
  double pnlAt(double price) => (price - entryPrice) * side.sign * lots * contractSize;
}
