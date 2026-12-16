import 'package:flutter/foundation.dart';

import '../../../core/data/json.dart';
import 'expert_plan.dart';
import 'expert_subscription.dart';

// ═══════════════════════════════════════════════════════════
// R6e: مشترك عند الخبير (`ExpertSubscriberRead`، `GET /me/subscribers`)
// ═══════════════════════════════════════════════════════════
//
// العقد (docs/api/openapi.json + docs/subscriptions.md): `id` (الاشتراك)،
// `subscriber {id, display_name, role}`، `plan {id, name}`، `status`، `price`
// (نص)، `currency`، `interval`، `current_period_start/end`، `cancel_at_period_end`،
// `past_due_since`، `ended_at`، `created_at`. ما في إيميل أبدًا (ولا منقرا لو إجا).

@immutable
final class ExpertSubscriber {
  const ExpertSubscriber({
    required this.id,
    required this.name,
    required this.planName,
    required this.status,
    required this.createdAt,
    this.price,
    this.currency,
    this.interval,
    this.currentPeriodEnd,
    this.cancelAtPeriodEnd = false,
    this.pastDueSince,
    this.endedAt,
  });

  /// معرّف الاشتراك
  final String id;

  /// `subscriber.display_name` (فاضي = الشاشة بتكتب "Subscriber")
  final String name;

  /// `plan.name` (فاضي = ما في سطر خطة)
  final String planName;
  final SubscriptionStatus status;
  final DateTime createdAt;

  /// null = الخادم ما بعت سعر صالح: ما في سطر سعر
  final double? price;
  final String? currency;
  final PlanInterval? interval;
  final DateTime? currentPeriodEnd;
  final bool cancelAtPeriodEnd;
  final DateTime? pastDueSince;
  final DateTime? endedAt;

  @override
  bool operator ==(Object other) =>
      other is ExpertSubscriber &&
      other.id == id &&
      other.name == name &&
      other.planName == planName &&
      other.status == status &&
      other.createdAt == createdAt &&
      other.price == price &&
      other.currency == currency &&
      other.interval == interval &&
      other.currentPeriodEnd == currentPeriodEnd &&
      other.cancelAtPeriodEnd == cancelAtPeriodEnd &&
      other.pastDueSince == pastDueSince &&
      other.endedAt == endedAt;

  @override
  int get hashCode => Object.hash(id, name, planName, status, createdAt, price, currency, interval, currentPeriodEnd,
      cancelAtPeriodEnd, pastDueSince, endedAt);
}

/// عنصر → domain. null (بينتشال بهدوء) لو ناقص: id، حالة معروفة، `created_at`.
/// باقي الحقول null = سطرها ما بينعرض (أبدًا "null" ولا عنوان فاضي).
ExpertSubscriber? expertSubscriberFromJson(Json json) {
  final id = json.string('id')?.trim();
  final status = SubscriptionStatus.fromApi(json.string('status')?.trim());
  final created = json.dateTime('created_at');
  if (id == null || id.isEmpty || status == null || created == null) return null;
  final price = json.number('price');
  final currency = json.string('currency')?.trim().toUpperCase();
  final interval = switch (json.string('interval')?.trim()) {
    'month' => PlanInterval.month,
    'year' => PlanInterval.year,
    _ => null,
  };
  final validPrice = price != null && price >= 0 && currency != null && currency.isNotEmpty;
  return ExpertSubscriber(
    id: id,
    name: json.object('subscriber')?.string('display_name')?.trim() ?? '',
    planName: json.object('plan')?.string('name')?.trim() ?? '',
    status: status,
    createdAt: created,
    price: validPrice ? price : null,
    currency: validPrice ? currency : null,
    interval: validPrice ? interval : null,
    currentPeriodEnd: json.dateTime('current_period_end'),
    cancelAtPeriodEnd: json.boolean('cancel_at_period_end') ?? false,
    pastDueSince: json.dateTime('past_due_since'),
    endedAt: json.dateTime('ended_at'),
  );
}
