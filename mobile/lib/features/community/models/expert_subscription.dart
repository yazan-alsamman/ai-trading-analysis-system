import 'package:flutter/foundation.dart';

import 'expert_plan.dart';

/// حالة الاشتراك (`SubscriptionStatus` بالـ backend)
enum SubscriptionStatus {
  trialing('trialing'),
  active('active'),
  pastDue('past_due'),
  canceled('canceled'),
  expired('expired');

  const SubscriptionStatus(this.apiValue);

  final String apiValue;

  static SubscriptionStatus? fromApi(String? value) {
    for (final s in values) {
      if (s.apiValue == value) return s;
    }
    return null;
  }
}

/// اشتراك المستخدم عند خبير (`SubscriptionRead`، `GET /me/subscriptions` = المصدر
/// الوحيد للحالة). بيانات الدفع (`payment_method`) والفواتير ما بتنقرا أبدًا.
@immutable
final class ExpertSubscription {
  const ExpertSubscription({
    required this.id,
    required this.expertId,
    required this.expertName,
    required this.planId,
    required this.planName,
    required this.status,
    required this.price,
    required this.currency,
    required this.interval,
    required this.perks,
    required this.currentPeriodEnd,
    required this.createdAt,
    this.cancelAtPeriodEnd = false,
    this.canceledAt,
    this.nextChargeAt,
    this.graceEndsAt,
    this.endedAt,
  });

  final String id;
  final String expertId;
  final String expertName;
  final String planId;
  final String planName;
  final SubscriptionStatus status;
  final double price;
  final String currency;
  final PlanInterval interval;
  final Map<String, bool> perks;

  /// آخر التجربة (`trialing`) / التجديد الجاي / آخر يوم بعد الإلغاء
  final DateTime currentPeriodEnd;
  final DateTime createdAt;

  /// انلغى بآخر الفترة (الوصول بيضل لـ [currentPeriodEnd]، و Resume بيرجّعه)
  final bool cancelAtPeriodEnd;
  final DateTime? canceledAt;
  final DateTime? nextChargeAt;

  /// `past_due`: آخر فترة السماح (3 أيام)
  final DateTime? graceEndsAt;
  final DateTime? endedAt;

  /// الوصول متل الخادم: تجربة / فعّال / دفعة متأخرة (فترة سماح)
  bool get isEntitled =>
      status == SubscriptionStatus.trialing ||
      status == SubscriptionStatus.active ||
      status == SubscriptionStatus.pastDue;

  bool hasPerk(String perk) => isEntitled && (perks[perk] ?? false);

  /// قاعدة الوصول للمحادثة (R6c): اشتراك مش منتهي وفيه ميزة `chat`
  bool get allowsChat => hasPerk('chat');

  /// التاريخ تحت "Subscribed": آخر التجربة / التجديد / النهاية بعد الإلغاء
  DateTime get renewsOn => nextChargeAt ?? currentPeriodEnd;
}
