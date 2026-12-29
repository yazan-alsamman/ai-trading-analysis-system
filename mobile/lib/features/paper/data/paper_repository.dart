import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_page.dart';
import '../../../core/network/api_providers.dart';
import '../models/paper_models.dart';
import '../models/paper_ticket.dart';

// ═══════════════════════════════════════════════════════════
// PaperRepository - حساب التدريب (docs/paper-trading.md، api/v1/paper.py)
// ═══════════════════════════════════════════════════════════
//
// كله تحت `/me/paper` (JWT بس)، 503 `not_configured` لما PAPER_TRADING_ENABLED=false:
//   GET    /account                 → PaperAccountRead (أول قراءة بتنشئ الحساب)
//   PATCH  /account {leverage}      → PaperAccountRead (422 invalid_leverage)
//   POST   /account/reset {initial_balance?} → PaperAccountRead
//   POST   /orders                  → 201 PaperOrderRead (السوق: filled + position_id)
//   GET    /orders?status=&limit=&offset=     → Page[PaperOrderRead]
//   DELETE /orders/{id}             → PaperOrderRead (409 not_pending)
//   GET    /positions?status=open|closed&limit=&offset= → Page[PaperPositionRead]
//   PATCH  /positions/{id} {stop_loss, take_profit} (null = بلا) → PaperPositionRead
//   POST   /positions/{id}/close    → PaperPositionRead (409 market_closed / not_open)
// الأخطاء = ApiException (detail.code → paper_failure.dart).

abstract interface class PaperRepository {
  Future<PaperAccount> account();

  Future<PaperAccount> setLeverage(int leverage);

  /// [initialBalance] null = رصيد الخادم الافتراضي
  Future<PaperAccount> reset({double? initialBalance});

  Future<PaperOrder> placeOrder(PaperOrderDraft draft);

  /// الأحدث أول؛ [status] null = الكل
  Future<ApiPage<PaperOrder>> orders({PaperOrderStatus? status, int offset = 0, int limit = paperPageSize});

  Future<PaperOrder> cancelOrder(String id);

  /// [open] true = المفتوحة (مع السعر الحالي والربح)، false = السجل (الأحدث أول)
  Future<ApiPage<PaperPosition>> positions({required bool open, int offset = 0, int limit = paperPageSize});

  Future<PaperPosition> updateLevels(String id, {double? stopLoss, double? takeProfit});

  Future<PaperPosition> closePosition(String id);
}

/// حجم صفحة السجل (الخادم: 1–100، الافتراضي 30)
const int paperPageSize = 30;

/// المفتوحة والمعلّقة بصفحة وحدة: حدود الخادم 50 / 50 (PAPER_MAX_*)
const int paperFullPage = 100;

final class ApiPaperRepository implements PaperRepository {
  ApiPaperRepository(this._client);

  final ApiClient _client;

  static const String base = '/me/paper';

  static Never _unreadable() => throw const ApiException(ApiErrorKind.server, message: 'Paper response not readable');

  static PaperAccount _account(Object? raw) => PaperAccount.fromJson(Json.from(raw)) ?? _unreadable();

  static PaperOrder _order(Object? raw) {
    final json = Json.from(raw);
    return (json == null ? null : PaperOrder.fromJson(json)) ?? _unreadable();
  }

  static PaperPosition _position(Object? raw) {
    final json = Json.from(raw);
    return (json == null ? null : PaperPosition.fromJson(json)) ?? _unreadable();
  }

  static String _id(String id) => Uri.encodeComponent(id);

  @override
  Future<PaperAccount> account() => _client.get('$base/account', decode: _account);

  @override
  Future<PaperAccount> setLeverage(int leverage) =>
      _client.patch('$base/account', body: {'leverage': leverage}, decode: _account);

  @override
  Future<PaperAccount> reset({double? initialBalance}) => _client.post(
        '$base/account/reset',
        body: {if (initialBalance != null) 'initial_balance': initialBalance},
        decode: _account,
      );

  @override
  Future<PaperOrder> placeOrder(PaperOrderDraft draft) =>
      _client.post('$base/orders', body: draft.toJson(), decode: _order);

  @override
  Future<ApiPage<PaperOrder>> orders({PaperOrderStatus? status, int offset = 0, int limit = paperPageSize}) => _client.get(
        '$base/orders',
        query: {if (status != null) 'status': status.apiValue, 'limit': limit, 'offset': offset},
        decode: (raw) => ApiPage.fromJson<PaperOrder>(raw, PaperOrder.fromJson) ?? _unreadable(),
      );

  @override
  Future<PaperOrder> cancelOrder(String id) => _client.delete('$base/orders/${_id(id)}', decode: _order);

  @override
  Future<ApiPage<PaperPosition>> positions({required bool open, int offset = 0, int limit = paperPageSize}) => _client.get(
        '$base/positions',
        query: {'status': open ? 'open' : 'closed', 'limit': limit, 'offset': offset},
        decode: (raw) => ApiPage.fromJson<PaperPosition>(raw, PaperPosition.fromJson) ?? _unreadable(),
      );

  @override
  Future<PaperPosition> updateLevels(String id, {double? stopLoss, double? takeProfit}) => _client.patch(
        '$base/positions/${_id(id)}',
        // الاتنين دايمًا: null بيشيل المستوى
        body: {'stop_loss': stopLoss, 'take_profit': takeProfit},
        decode: _position,
      );

  @override
  Future<PaperPosition> closePosition(String id) =>
      _client.post('$base/positions/${_id(id)}/close', decode: _position);
}

/// الخادم دايمًا؛ نسخة جديدة لكل حساب (H5d)
final paperRepositoryProvider = Provider<PaperRepository>((ref) {
  ref.watch(cacheOwnerProvider);
  return ApiPaperRepository(ref.watch(apiClientProvider));
});

/// ساعة الميزة (الاختبارات: وقت ثابت)
final paperClockProvider = Provider<DateTime Function()>((ref) => DateTime.now);
