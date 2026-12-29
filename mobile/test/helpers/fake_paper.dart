import 'dart:async';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_page.dart';
import 'package:trading_app/features/paper/data/paper_repository.dart';
import 'package:trading_app/features/paper/models/paper_models.dart';
import 'package:trading_app/features/paper/models/paper_ticket.dart';

import 'fake_ai_setups.dart' show kTestGoldId;

// MOBILE-PAPER: حساب التدريب بالذاكرة (للاختبارات بس) بأشكال الخادم
// (`PaperAccountRead` / `PaperOrderRead` / `PaperPositionRead`).

const _instrument = {'id': kTestGoldId, 'symbol': 'XAU/USD', 'price_precision': 2};

Map<String, Object?> paperAccountJson({
  double balance = 10000,
  double equity = 10000,
  double unrealized = 0,
  double realized = 0,
  double marginUsed = 0,
  int leverage = 100,
  int open = 0,
  int pending = 0,
  double todayPnl = 0,
  double initial = 10000,
}) =>
    {
      'currency': 'USD',
      'initial_balance': initial,
      'balance': balance,
      'equity': equity,
      'unrealized_pnl': unrealized,
      'realized_pnl': realized,
      'margin_used': marginUsed,
      'free_margin': equity - marginUsed,
      'margin_level_pct': marginUsed > 0 ? equity / marginUsed * 100 : null,
      'leverage': leverage,
      'return_pct': (equity - initial) / initial * 100,
      'today_pnl': todayPnl,
      'today_pnl_pct': null,
      'open_positions': open,
      'pending_orders': pending,
      'created_at': '2026-10-01T08:00:00Z',
      'reset_at': null,
    };

Map<String, Object?> paperPositionJson({
  String id = 'pos-1',
  String side = 'buy',
  double lots = 0.1,
  double entry = 2400,
  double? current = 2410,
  double? stopLoss,
  double? takeProfit,
  String status = 'open',
  double? closePrice,
  String? closeReason,
  double? pnl,
  String openedAt = '2026-10-21T13:00:00Z',
  String? closedAt,
}) {
  final sign = side == 'buy' ? 1 : -1;
  return {
    'id': id,
    'instrument': _instrument,
    'side': side,
    'lots': lots,
    'contract_size': 100,
    'entry_price': entry,
    'stop_loss': stopLoss,
    'take_profit': takeProfit,
    'margin': entry * lots * 100 / 100,
    'cost': 2.5,
    'status': status,
    'opened_at': openedAt,
    'current_price': status == 'open' ? current : null,
    'unrealized_pnl': status == 'open' && current != null ? (current - entry) * sign * lots * 100 : null,
    'closed_at': closedAt,
    'close_price': closePrice,
    'close_reason': closeReason,
    'pnl': pnl,
  };
}

Map<String, Object?> paperOrderJson({
  String id = 'ord-1',
  String side = 'buy',
  String type = 'limit',
  double lots = 0.1,
  double? price = 2390,
  String status = 'pending',
  String? rejectReason,
  double? fillPrice,
  String? positionId,
  double? stopLoss,
  double? takeProfit,
}) =>
    {
      'id': id,
      'instrument': _instrument,
      'side': side,
      'type': type,
      'lots': lots,
      'price': price,
      'stop_loss': stopLoss,
      'take_profit': takeProfit,
      'status': status,
      'reject_reason': rejectReason,
      'fill_price': fillPrice,
      'position_id': positionId,
      'created_at': '2026-10-21T13:30:00Z',
      'filled_at': null,
      'cancelled_at': null,
    };

/// خادم حساب التدريب بالذاكرة. [off] = 503 `not_configured` لكل طلب (الافتراضي
/// بالـ testScope: المداخل مخفية). [error] بيرمي بكل طلب؛ [actionError] بالعمليات بس.
class FakePaperServer implements PaperRepository {
  FakePaperServer({
    Map<String, Object?>? account,
    List<Map<String, Object?>>? open,
    List<Map<String, Object?>>? pending,
    List<Map<String, Object?>>? closed,
    List<Map<String, Object?>>? otherOrders,
  })  : accountJson = account ?? paperAccountJson(),
        open = open ?? [],
        pending = pending ?? [],
        closed = closed ?? [],
        otherOrders = otherOrders ?? [];

  factory FakePaperServer.off() => FakePaperServer()..error = paperOffError;

  static const paperOffError =
      ApiException(ApiErrorKind.server, statusCode: 503, code: 'not_configured', message: 'paper trading is turned off');

  Map<String, Object?> accountJson;
  final List<Map<String, Object?>> open;
  final List<Map<String, Object?>> pending;
  final List<Map<String, Object?>> closed;

  /// أوامر مرفوضة / ملغاة (بـ `GET /orders` بلا حالة)
  final List<Map<String, Object?>> otherOrders;
  Object? error;
  Object? actionError;

  /// لحد ما يكمل: `GET /account` ما بيرد (حالة التحميل)
  Completer<void>? hold;
  final List<PaperOrderDraft> placed = [];
  final List<String> calls = [];
  int accountCalls = 0;

  /// أمر السوق: الحالة يلي بترجع (filled = صفقة جديدة)
  String marketStatus = 'filled';

  void _check() {
    if (error != null) throw error!;
  }

  void _act(String name) {
    calls.add(name);
    _check();
    if (actionError != null) throw actionError!;
  }

  ApiPage<T> _page<T extends Object>(List<Map<String, Object?>> rows, T? Function(Json) parse, int offset, int limit) =>
      ApiPage.fromJson<T>(
        {'items': rows.skip(offset).take(limit).toList(), 'total': rows.length, 'limit': limit, 'offset': offset},
        parse,
      )!;

  @override
  Future<PaperAccount> account() async {
    accountCalls++;
    await hold?.future;
    _check();
    return PaperAccount.fromJson(Json(accountJson))!;
  }

  @override
  Future<PaperAccount> setLeverage(int leverage) async {
    _act('leverage:$leverage');
    accountJson = {...accountJson, 'leverage': leverage};
    return account();
  }

  @override
  Future<PaperAccount> reset({double? initialBalance}) async {
    _act('reset:${initialBalance ?? ''}');
    open.clear();
    pending.clear();
    closed.clear();
    final b = initialBalance ?? 10000;
    accountJson = paperAccountJson(balance: b, equity: b, initial: b, leverage: accountJson['leverage']! as int);
    return account();
  }

  @override
  Future<PaperOrder> placeOrder(PaperOrderDraft draft) async {
    _act('place');
    placed.add(draft);
    final id = 'ord-${placed.length + 10}';
    if (draft.type.pending) {
      final json = paperOrderJson(id: id, side: draft.side.apiValue, type: draft.type.apiValue, lots: draft.lots, price: draft.price);
      pending.insert(0, json);
      return PaperOrder.fromJson(Json(json))!;
    }
    final positionId = 'pos-${placed.length + 10}';
    open.insert(0, paperPositionJson(id: positionId, side: draft.side.apiValue, lots: draft.lots, entry: 2400, current: 2400));
    return PaperOrder.fromJson(Json(paperOrderJson(
      id: id,
      side: draft.side.apiValue,
      type: 'market',
      lots: draft.lots,
      price: null,
      status: marketStatus,
      fillPrice: 2400,
      positionId: positionId,
    )))!;
  }

  @override
  Future<ApiPage<PaperOrder>> orders({PaperOrderStatus? status, int offset = 0, int limit = paperPageSize}) async {
    _check();
    final rows = status == PaperOrderStatus.pending ? pending : [...pending, ...otherOrders];
    return _page(rows, PaperOrder.fromJson, offset, limit);
  }

  @override
  Future<PaperOrder> cancelOrder(String id) async {
    _act('cancel:$id');
    final i = pending.indexWhere((o) => o['id'] == id);
    if (i < 0) throw const ApiException(ApiErrorKind.conflict, statusCode: 409, code: 'not_pending');
    final json = {...pending.removeAt(i), 'status': 'cancelled'};
    return PaperOrder.fromJson(Json(json))!;
  }

  @override
  Future<ApiPage<PaperPosition>> positions({required bool open, int offset = 0, int limit = paperPageSize}) async {
    _check();
    return _page(open ? this.open : closed, PaperPosition.fromJson, offset, limit);
  }

  @override
  Future<PaperPosition> updateLevels(String id, {double? stopLoss, double? takeProfit}) async {
    _act('levels:$id:$stopLoss:$takeProfit');
    final i = open.indexWhere((p) => p['id'] == id);
    open[i] = {...open[i], 'stop_loss': stopLoss, 'take_profit': takeProfit};
    return PaperPosition.fromJson(Json(open[i]))!;
  }

  @override
  Future<PaperPosition> closePosition(String id) async {
    _act('close:$id');
    final i = open.indexWhere((p) => p['id'] == id);
    final row = open.removeAt(i);
    final json = {...row, 'status': 'closed', 'close_price': row['current_price'], 'close_reason': 'manual', 'pnl': 97.5};
    closed.insert(0, json);
    return PaperPosition.fromJson(Json(json))!;
  }
}
