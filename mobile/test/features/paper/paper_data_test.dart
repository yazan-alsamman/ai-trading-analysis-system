import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/notifications/data/notifications_repository.dart';
import 'package:trading_app/features/notifications/models/push_message.dart';
import 'package:trading_app/features/paper/data/paper_repository.dart';
import 'package:trading_app/features/paper/models/paper_failure.dart';
import 'package:trading_app/features/paper/models/paper_models.dart';
import 'package:trading_app/features/paper/models/paper_ticket.dart';
import 'package:trading_app/features/risk/models/position_size.dart';
import 'package:trading_app/l10n/app_localizations.dart';

import '../../helpers/fake_ai_setups.dart' show kTestGoldId;
import '../../helpers/fake_api.dart';
import '../../helpers/fake_paper.dart';

// MOBILE-PAPER: العقد (كل طلب وجسمه، قراءة الـ JSON)، كل رمز خطأ ونصّه،
// قواعد التذكرة (كل نوع أمر)، الهامش، الملخّص الحي، والإشعار.

AppLocalizations _l10n(String code) => AppLocalizations(Locale(code));

ApiPaperRepository _repo(FakeApiAdapter adapter) => ApiPaperRepository(fakeApiClient(adapter));

Map<String, Object?> _page(List<Map<String, Object?>> items) => {'items': items, 'total': items.length, 'limit': 30, 'offset': 0};

Map<String, Object?>? _body(RequestOptions r) {
  final data = r.data;
  if (data == null) return null;
  return (data is String ? jsonDecode(data) : data) as Map<String, Object?>;
}

FakeApiAdapter _error(int status, [String? code, Map<String, String> headers = const {}]) => FakeApiAdapter(
      (_) => FakeReply(status, code == null ? {'detail': 'nope'} : {'detail': {'code': code, 'message': 'server text'}}, headers),
    );

void main() {
  group('ApiPaperRepository requests', () {
    test('GET /account parses the summary', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, paperAccountJson(
            balance: 10120,
            equity: 10220,
            unrealized: 100,
            realized: 120,
            marginUsed: 240,
            open: 1,
            pending: 2,
            todayPnl: 55,
          )));
      final account = await _repo(adapter).account();
      final request = adapter.to('/me/paper/account').single;
      expect(request.method, 'GET');
      expect(account.balance, 10120);
      expect(account.equity, 10220);
      expect(account.unrealizedPnl, 100);
      expect(account.realizedPnl, 120);
      expect(account.marginUsed, 240);
      expect(account.freeMargin, closeTo(9980, 1e-9));
      expect(account.marginLevelPct, closeTo(10220 / 240 * 100, 1e-9));
      expect(account.leverage, 100);
      expect(account.returnPct, closeTo(2.2, 1e-9));
      expect(account.todayPnl, 55);
      expect(account.openPositions, 1);
      expect(account.pendingOrders, 2);
      expect(account.currency, 'USD');
      expect(account.canChangeLeverage, isFalse);
      expect(account.createdAt, DateTime.utc(2026, 10, 1, 8));
    });

    test('an unreadable summary is a server error', () async {
      final adapter = FakeApiAdapter((_) => const FakeReply(200, {'balance': 'x'}));
      await expectLater(_repo(adapter).account(), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.server)));
    });

    test('PATCH /account sends the leverage', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, paperAccountJson(leverage: 50)));
      final account = await _repo(adapter).setLeverage(50);
      final r = adapter.to('/me/paper/account').single;
      expect(r.method, 'PATCH');
      expect(_body(r), {'leverage': 50});
      expect(account.leverage, 50);
    });

    test('POST /account/reset with and without a balance', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, paperAccountJson(balance: 5000, equity: 5000, initial: 5000)));
      await _repo(adapter).reset(initialBalance: 5000);
      await _repo(adapter).reset();
      final calls = adapter.to('/me/paper/account/reset');
      expect(calls.map((r) => r.method), ['POST', 'POST']);
      expect(_body(calls.first), {'initial_balance': 5000.0});
      expect(_body(calls.last), <String, Object?>{});
    });

    for (final type in PaperOrderType.values) {
      test('POST /orders: ${type.name} body (201)', () async {
        final adapter = FakeApiAdapter((_) => FakeReply(
              201,
              paperOrderJson(
                type: type.apiValue,
                price: type.pending ? 2390 : null,
                status: type.pending ? 'pending' : 'filled',
                positionId: type.pending ? null : 'pos-9',
                fillPrice: type.pending ? null : 2401.5,
              ),
            ));
        final order = await _repo(adapter).placeOrder(PaperOrderDraft(
          instrumentId: kTestGoldId,
          side: PaperSide.sell,
          type: type,
          lots: 0.2,
          price: type.pending ? 2390 : 2999, // السوق: السعر ما بينبعت أبدًا
          stopLoss: 2420,
          takeProfit: 2350,
        ));
        final r = adapter.to('/me/paper/orders').single;
        expect(r.method, 'POST');
        expect(_body(r), {
          'instrument_id': kTestGoldId,
          'side': 'sell',
          'type': type.apiValue,
          'lots': 0.2,
          if (type.pending) 'price': 2390.0,
          'stop_loss': 2420.0,
          'take_profit': 2350.0,
        });
        expect(order.type, type);
        expect(order.status, type.pending ? PaperOrderStatus.pending : PaperOrderStatus.filled);
        expect(order.positionId, type.pending ? isNull : 'pos-9');
      });
    }

    test('POST /orders leaves SL / TP out when empty', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(201, paperOrderJson(type: 'market', price: null, status: 'filled')));
      await _repo(adapter).placeOrder(
        const PaperOrderDraft(instrumentId: kTestGoldId, side: PaperSide.buy, type: PaperOrderType.market, lots: 0.01),
      );
      expect(_body(adapter.requests.single), {'instrument_id': kTestGoldId, 'side': 'buy', 'type': 'market', 'lots': 0.01});
    });

    test('GET /orders with status and paging; a broken row is dropped', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, _page([
            paperOrderJson(status: 'rejected', rejectReason: 'insufficient_margin'),
            {'id': 'broken'},
          ])));
      final page = await _repo(adapter).orders(status: PaperOrderStatus.pending, offset: 30, limit: 100);
      expect(adapter.requests.single.queryParameters, {'status': 'pending', 'limit': 100, 'offset': 30});
      expect(page.items.single.status, PaperOrderStatus.rejected);
      expect(page.items.single.rejectReason, 'insufficient_margin');
      await _repo(adapter).orders();
      expect(adapter.requests.last.queryParameters, {'limit': paperPageSize, 'offset': 0});
    });

    test('DELETE /orders/{id} cancels', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, paperOrderJson(status: 'cancelled')));
      final order = await _repo(adapter).cancelOrder('ord 1');
      final r = adapter.requests.single;
      expect(r.method, 'DELETE');
      expect(r.uri.path, endsWith('/me/paper/orders/ord%201'));
      expect(order.status, PaperOrderStatus.cancelled);
    });

    test('GET /positions open and closed', () async {
      final adapter = FakeApiAdapter((o) => FakeReply(200, _page([
            if (o.queryParameters['status'] == 'open')
              paperPositionJson(stopLoss: 2380, takeProfit: 2450)
            else
              paperPositionJson(
                id: 'c1',
                status: 'closed',
                closePrice: 2380,
                closeReason: 'stop_loss',
                pnl: -202.5,
                closedAt: '2026-10-21T13:40:00Z',
              ),
          ])));
      final open = await _repo(adapter).positions(open: true, limit: 100);
      final closed = await _repo(adapter).positions(open: false);
      expect(adapter.requests.first.queryParameters, {'status': 'open', 'limit': 100, 'offset': 0});
      expect(adapter.requests.last.queryParameters['status'], 'closed');
      final p = open.items.single;
      expect((p.open, p.entryPrice, p.currentPrice), (true, 2400.0, 2410.0));
      expect(p.unrealizedPnl, closeTo(100, 1e-9));
      expect((p.stopLoss, p.takeProfit, p.contractSize), (2380.0, 2450.0, 100.0));
      expect(p.instrument!.id, kTestGoldId);
      expect(p.pnlAt(2390), closeTo(-100, 1e-9));
      final c = closed.items.single;
      expect((c.open, c.closePrice, c.closeReason, c.pnl), (false, 2380.0, PaperCloseReason.stopLoss, -202.5));
      expect(c.closedAt, DateTime.utc(2026, 10, 21, 13, 40));
    });

    test('PATCH /positions/{id} sends both levels (null removes)', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, paperPositionJson(stopLoss: 2390)));
      await _repo(adapter).updateLevels('pos-1', stopLoss: 2390);
      final r = adapter.requests.single;
      expect(r.method, 'PATCH');
      expect(_body(r), {'stop_loss': 2390.0, 'take_profit': null});
    });

    test('POST /positions/{id}/close', () async {
      final adapter = FakeApiAdapter((_) => FakeReply(200, paperPositionJson(status: 'closed', closePrice: 2410, closeReason: 'manual', pnl: 97.5)));
      final p = await _repo(adapter).closePosition('pos-1');
      expect(adapter.requests.single.method, 'POST');
      expect(adapter.requests.single.uri.path, endsWith('/me/paper/positions/pos-1/close'));
      expect((p.open, p.pnl, p.closeReason), (false, 97.5, PaperCloseReason.manual));
    });
  });

  group('errors', () {
    final en = _l10n('en');
    final ar = _l10n('ar');

    for (final (status, code, text) in [
      (409, 'market_closed', en.paperErrMarketClosed),
      (409, 'no_price', en.paperErrNoPrice),
      (409, 'too_many_positions', en.paperErrTooManyPositions),
      (409, 'too_many_orders', en.paperErrTooManyOrders),
      (409, 'not_pending', en.paperErrNotPending),
      (409, 'not_open', en.paperErrNotOpen),
      (422, 'invalid_lots', en.paperErrInvalidLots),
      (422, 'invalid_price', en.paperErrInvalidPrice),
      (422, 'invalid_stop_loss', en.paperErrInvalidStopLoss),
      (422, 'invalid_take_profit', en.paperErrInvalidTakeProfit),
      (422, 'insufficient_margin', en.paperErrInsufficientMargin),
      (422, 'unsupported_currency', en.paperErrNotTradable),
      (422, 'no_contract_spec', en.paperErrNotTradable),
      (422, 'inactive_instrument', en.paperErrNotTradable),
      (422, 'invalid_leverage', en.paperErrInvalidLeverage),
      (503, 'not_configured', en.paperUnavailableBody),
    ]) {
      test('$status $code → its own text (never the server English)', () async {
        final error = await _repo(_error(status, code)).placeOrder(
          const PaperOrderDraft(instrumentId: kTestGoldId, side: PaperSide.buy, type: PaperOrderType.market, lots: 0.01),
        ).then<Object>((_) => fail('no error'), onError: (Object e) => e);
        expect(error, isA<ApiException>().having((e) => e.code, 'code', code));
        expect(paperErrorText(en, error), text);
        expect(paperErrorText(ar, error), isNot(contains('server text')));
      });
    }

    test('Arabic codes are Arabic', () {
      const e = ApiException(ApiErrorKind.validation, statusCode: 422, code: 'insufficient_margin');
      expect(paperErrorText(ar, e), ar.paperErrInsufficientMargin);
      expect(ar.paperErrInsufficientMargin, contains('افتراضي'));
    });

    test('status without a known code', () async {
      Future<Object> fail0(FakeApiAdapter a) => _repo(a).account().then<Object>((_) => fail('no error'), onError: (Object e) => e);
      expect(paperErrorText(en, await fail0(_error(401))), en.paperErrSession);
      expect(paperErrorText(en, await fail0(_error(403))), en.paperErrForbidden);
      expect(paperErrorText(en, await fail0(_error(404))), en.paperErrNotFound);
      expect(paperErrorText(en, await fail0(_error(409))), en.paperErrConflict);
      expect(paperErrorText(en, await fail0(_error(422))), en.paperErrRejected);
      expect(paperErrorText(en, await fail0(_error(429, null, {'Retry-After': '30'}))), en.apiErrRateLimitedIn(30));
      expect(paperErrorText(en, await fail0(_error(503))), en.paperUnavailableBody);
    });

    test('screen failure kinds: offline, 401, 403, 404, 429 Retry-After, 503, other', () async {
      Future<PaperFailure> kind(FakeApiAdapter a) =>
          _repo(a).account().then<PaperFailure>((_) => fail('no error'), onError: (Object e) => paperFailureFrom(e));
      final offline = FakeApiAdapter((_) => FakeReply.fail((o) => DioException.connectionError(requestOptions: o, reason: 'x')));
      expect((await kind(offline)).kind, PaperFailureKind.offline);
      expect((await kind(_error(401))).kind, PaperFailureKind.sessionEnded);
      expect((await kind(_error(401))).canRetry, isFalse);
      expect((await kind(_error(403))).kind, PaperFailureKind.forbidden);
      expect((await kind(_error(404))).kind, PaperFailureKind.notFound);
      final limited = await kind(_error(429, null, {'Retry-After': '12'}));
      expect((limited.kind, limited.retryAfter), (PaperFailureKind.rateLimited, const Duration(seconds: 12)));
      expect(paperFailureText(en, limited), en.apiErrRateLimitedIn(12));
      final off = await kind(_error(503, 'not_configured'));
      expect(off.kind, PaperFailureKind.unavailable);
      expect(paperFailureText(ar, off), ar.paperUnavailableBody);
      expect((await kind(_error(500))).kind, PaperFailureKind.generic);
      expect(isPaperOff(FakePaperServer.paperOffError), isTrue);
      expect(isPaperOff(const ApiException(ApiErrorKind.network)), isFalse);
    });
  });

  group('ticket rules', () {
    const rules = PaperLotRules(min: 0.01, step: 0.01, max: 50);
    PaperTicketIssue? check({
      PaperSide side = PaperSide.buy,
      PaperOrderType type = PaperOrderType.market,
      double? lots = 0.1,
      double? price,
      double? sl,
      double? tp,
      double? reference = 2400,
    }) =>
        checkPaperTicket(rules: rules, side: side, type: type, lots: lots, price: price, stopLoss: sl, takeProfit: tp, reference: reference);

    test('lots: missing, range, step', () {
      expect(check(lots: null), PaperTicketIssue.lotsMissing);
      expect(check(lots: 0.001), PaperTicketIssue.lotsOutOfRange);
      expect(check(lots: 51), PaperTicketIssue.lotsOutOfRange);
      expect(check(lots: 0.015), PaperTicketIssue.lotsStep);
      expect(check(lots: 0.3), isNull, reason: '0.3 is a multiple of 0.01 despite float error');
    });

    test('market: needs a live price; SL / TP on the right side of it', () {
      expect(check(reference: null), PaperTicketIssue.noPrice);
      expect(check(), isNull);
      expect(check(sl: 2410), PaperTicketIssue.stopLossWrongSide);
      expect(check(tp: 2390), PaperTicketIssue.takeProfitWrongSide);
      expect(check(sl: 2390, tp: 2410), isNull);
      expect(check(side: PaperSide.sell, sl: 2390), PaperTicketIssue.stopLossWrongSide);
      expect(check(side: PaperSide.sell, tp: 2410), PaperTicketIssue.takeProfitWrongSide);
      expect(check(side: PaperSide.sell, sl: 2410, tp: 2390), isNull);
    });

    for (final (side, type, ok, wrong) in [
      (PaperSide.buy, PaperOrderType.limit, 2390.0, 2410.0),
      (PaperSide.sell, PaperOrderType.limit, 2410.0, 2390.0),
      (PaperSide.buy, PaperOrderType.stop, 2410.0, 2390.0),
      (PaperSide.sell, PaperOrderType.stop, 2390.0, 2410.0),
    ]) {
      test('${side.name} ${type.name}: $ok ok, $wrong and the price itself rejected', () {
        expect(check(side: side, type: type, price: ok), isNull);
        expect(check(side: side, type: type, price: wrong), PaperTicketIssue.priceWrongSide);
        expect(check(side: side, type: type, price: 2400), PaperTicketIssue.priceWrongSide);
        expect(check(side: side, type: type, price: null), PaperTicketIssue.priceMissing);
        // بلا سعر حي: الخادم بيحكم على الجهة
        expect(check(side: side, type: type, price: wrong, reference: null), isNull);
        expect(paperTriggerWantsAbove(side, type), ok > 2400);
      });
    }

    test('pending SL / TP are checked against the order price', () {
      expect(check(type: PaperOrderType.limit, price: 2390, sl: 2395), PaperTicketIssue.stopLossWrongSide);
      expect(check(type: PaperOrderType.limit, price: 2390, sl: 2380, tp: 2395), isNull);
    });

    test('nudge stays on the step and inside the range (position_size rounding)', () {
      expect(rules.nudge(0.1, up: true), 0.11);
      expect(rules.nudge(0.01, up: false), 0.01);
      expect(rules.nudge(50, up: true), 50);
      expect(rules.nudge(null, up: true), 0.02);
      expect(rules.nudge(0.104, up: true), 0.11);
      expect(roundLotsToStep(0.1 + 0.2, 0.01), 0.3);
      expect(PaperLotRules.of(null).max, 100);
      const spec = ContractSpec(contractSize: 100, lotStep: 0.1, minLot: 0.1, maxLot: 10);
      expect((PaperLotRules.of(spec).min, PaperLotRules.of(spec).step, PaperLotRules.of(spec).max), (0.1, 0.1, 10.0));
    });

    test('draft entry: market = reference, pending = its price', () {
      const d = PaperOrderDraft(instrumentId: 'g', side: PaperSide.buy, type: PaperOrderType.stop, lots: 1, price: 2410);
      expect(d.entry(2400), 2410);
      const m = PaperOrderDraft(instrumentId: 'g', side: PaperSide.buy, type: PaperOrderType.market, lots: 1);
      expect(m.entry(2400), 2400);
    });
  });

  group('margin and live summary', () {
    test('margin = entry × lots × contract × max(1/leverage, margin rate)', () {
      const spec = ContractSpec(contractSize: 100, lotStep: 0.01);
      expect(paperMarginPreview(spec: spec, entry: 2400, lots: 0.1, leverage: 100), closeTo(240, 1e-9));
      const rated = ContractSpec(contractSize: 100, lotStep: 0.01, marginRate: 0.05);
      expect(paperMarginPreview(spec: rated, entry: 2400, lots: 0.1, leverage: 100), closeTo(1200, 1e-9));
      expect(paperMarginPreview(spec: null, entry: 2400, lots: 0.1, leverage: 100), isNull);
      expect(paperMarginPreview(spec: spec, entry: null, lots: 0.1, leverage: 100), isNull);
    });

    test('live P/L replaces the server value; a missing one keeps the server total', () {
      final account = PaperAccount.fromJson(Json(paperAccountJson(
        balance: 10000,
        equity: 10100,
        unrealized: 100,
        marginUsed: 480,
        todayPnl: 150,
      )))!;
      final live = PaperLiveSummary.of(account, [80, 70]);
      expect(live.unrealizedPnl, 150);
      expect(live.equity, 10150);
      expect(live.freeMargin, 10150 - 480);
      expect(live.marginLevelPct, closeTo(10150 / 480 * 100, 1e-9));
      expect(live.returnPct, closeTo(1.5, 1e-9));
      expect(live.todayPnl, 200);
      final mixed = PaperLiveSummary.of(account, [80, null]);
      expect(mixed.unrealizedPnl, 100);
      expect(mixed.equity, 10100);
      final none = PaperLiveSummary.of(PaperAccount.fromJson(Json(paperAccountJson()))!, const []);
      expect((none.unrealizedPnl, none.marginLevelPct), (0.0, null));
    });
  });

  group('paper_trade deep link', () {
    test('push screen paper_trade → position / order', () {
      PushMessage push(Map<String, String> data) => PushMessage(data: data);
      expect(
        pushTarget(push({'notification_id': 'n', 'type': 'paper_trade', 'screen': 'paper_trade', 'paper_event': 'stop_loss', 'position_id': 'p1', 'order_id': 'o1'})),
        const PaperTradeTarget(positionId: 'p1', orderId: 'o1'),
      );
      expect(
        pushTarget(push({'notification_id': 'n', 'type': 'paper_trade', 'screen': 'paper_trade', 'order_id': 'o2'})),
        const PaperTradeTarget(orderId: 'o2'),
      );
      expect(pushTarget(push({'notification_id': 'n', 'type': 'paper_trade', 'position_id': 'p3'})), const PaperTradeTarget(positionId: 'p3'));
      expect(notificationTarget(type: 'paper_trade', positionId: 'p', orderId: 'o'), const PaperTradeTarget(positionId: 'p', orderId: 'o'));
    });

    test('the inbox DTO keeps data.position_id / order_id', () {
      final n = const NotificationDto(Json({
        'id': 'n1',
        'type': 'paper_trade',
        'title': 'Order filled',
        'body': '',
        'created_at': '2026-10-21T14:00:00Z',
        'data': {'event': 'order_filled', 'position_id': 'p1', 'order_id': 'o1'},
      })).toDomain()!;
      expect((n.positionId, n.orderId), ('p1', 'o1'));
      expect(n.withRead(true).positionId, 'p1');
    });
  });
}
