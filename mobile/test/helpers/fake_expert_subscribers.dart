// R6e: `GET /me/subscribers` in memory. Rows have the server shape
// (`ExpertSubscriberRead`) and pass through the real parser; paging and the
// status filter work like the server. Never the real network.

import 'dart:async';

import 'package:trading_app/features/community/data/expert_subscribers_repository.dart';
import 'package:trading_app/features/community/models/expert_subscription.dart';

/// One `ExpertSubscriberRead` (nullable fields as the contract allows)
Map<String, Object?> fakeSubscriberRow({
  required String id,
  String name = 'Omar Trader',
  String status = 'active',
  String planName = 'Gold Pro',
  String price = '29.00',
  String currency = 'USD',
  String interval = 'month',
  String? periodEnd = '2027-01-10T09:00:00Z',
  bool cancelAtPeriodEnd = false,
  String? pastDueSince,
  String? endedAt,
  String createdAt = '2026-11-10T09:00:00Z',
}) =>
    {
      'id': id,
      'subscriber': {'id': 'user-$id', 'display_name': name, 'role': 'trader'},
      'plan': {'id': 'plan-1', 'name': planName},
      'status': status,
      'price': price,
      'currency': currency,
      'interval': interval,
      'current_period_start': '2026-12-10T09:00:00Z',
      'current_period_end': periodEnd,
      'cancel_at_period_end': cancelAtPeriodEnd,
      'past_due_since': pastDueSince,
      'ended_at': endedAt,
      'created_at': createdAt,
    };

class FakeExpertSubscribersRepository implements ExpertSubscribersRepository {
  FakeExpertSubscribersRepository({List<Map<String, Object?>>? rows, this.pageSize = 50}) : rows = [...?rows];

  final List<Map<String, Object?>> rows;
  final int pageSize;

  /// 403 (not an expert any more)
  bool forbidden = false;
  Object? failNext;
  Completer<void>? gate;

  /// (status, offset) of every call
  final List<(SubscriptionStatus?, int)> calls = [];

  @override
  Future<ExpertSubscribersPage> page({SubscriptionStatus? status, required int offset}) async {
    calls.add((status, offset));
    if (gate case final g?) await g.future;
    if (forbidden) throw const ExpertSubscribersForbiddenException();
    if (failNext case final e?) {
      failNext = null;
      throw e;
    }
    final matching = [for (final r in rows) if (status == null || r['status'] == status.apiValue) r];
    final items = matching.skip(offset).take(pageSize).toList();
    return expertSubscribersPageFromJson(
      {'items': items, 'total': matching.length, 'limit': pageSize, 'offset': offset},
    )!;
  }
}
