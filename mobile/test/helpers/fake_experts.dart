// R8: خبراء واشتراكات وهمية للاختبارات بس (D0 2: المحاكاة انحذفت من lib/،
// الخبراء والاشتراكات حقيقيين دايمًا). الصفوف بشكل الخادم بالزبط (`ExpertCard`
// / `ExpertDetail` / `SubscriptionRead`) وبتمرق بالـ parsers الحقيقية.

import 'dart:async';

import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/core/network/api_page.dart';
import 'package:trading_app/features/community/data/expert_subscriptions_repository.dart';
import 'package:trading_app/features/community/data/experts_repository.dart';
import 'package:trading_app/features/community/models/expert.dart';
import 'package:trading_app/features/community/models/expert_subscription.dart';

const kLinaId = 'expert-1';
const kOmarId = 'expert-2';
const kSaraId = 'expert-3';
const kTestCheckoutHost = 'pay.test.invalid';

/// `PlanRead`
Map<String, Object?> fakePlanRow({
  required String id,
  required String expertId,
  required String name,
  String price = '29.00',
  String currency = 'USD',
  String interval = 'month',
  int trialDays = 0,
  Map<String, bool> perks = const {'premium_posts': true, 'chat': true, 'signals_feed': false},
  bool isActive = true,
  String description = '',
}) =>
    {
      'id': id,
      'expert_id': expertId,
      'name': name,
      'description': description,
      'price': price,
      'currency': currency,
      'interval': interval,
      'trial_days': trialDays,
      'perks': perks,
      'is_active': isActive,
      'created_at': '2026-11-01T00:00:00Z',
    };

/// `ExpertDetail` كامل (القائمة بتاخد منه `ExpertCard` + `cheapest_plan`)
Map<String, Object?> fakeExpertRow({
  required String id,
  required String name,
  String headline = '',
  List<Object?> markets = const ['gold', 'forex'],
  List<Object?> languages = const ['ar', 'en'],
  bool chatEnabled = true,
  String? hint,
  List<Map<String, Object?>> plans = const [],
}) =>
    {
      'id': id,
      'display_name': name,
      'headline': headline,
      'markets': markets,
      'languages': languages,
      'chat_enabled': chatEnabled,
      'response_time_hint': hint,
      'followers_count': 3,
      'subscribers_count': 2,
      'rating': null,
      'is_subscribed': false,
      'bio': '**Bio** in Markdown',
      'member_since': '2026-01-01T00:00:00Z',
      'plans': plans,
      'entitlements': const {'premium_posts': false, 'chat': false, 'signals_feed': false},
      'recent_posts': const [],
    };

/// صف القائمة من صف التفاصيل: بدون `plans` / `bio`، مع `cheapest_plan` (`PlanBrief`)
Map<String, Object?> expertCardOf(Map<String, Object?> detail) {
  final plans = [
    for (final p in (detail['plans']! as List).cast<Map<String, Object?>>())
      if (p['is_active'] == true) p,
  ]..sort((a, b) => double.parse(a['price']! as String).compareTo(double.parse(b['price']! as String)));
  final cheapest = plans.isEmpty ? null : plans.first;
  return {
    for (final e in detail.entries)
      if (!const {'plans', 'bio', 'member_since', 'entitlements', 'recent_posts'}.contains(e.key)) e.key: e.value,
    'cheapest_plan': cheapest == null
        ? null
        : {for (final k in const ['id', 'name', 'price', 'currency', 'interval', 'trial_days']) k: cheapest[k]},
  };
}

/// 3 خبراء: لينا (خطة شهرية بدون تجربة)، عمر (تجربة 7 أيام)، سارة (خطتين)
List<Map<String, Object?>> fakeExpertRows() => [
      fakeExpertRow(
        id: kLinaId,
        name: 'Lina Haddad',
        headline: 'Gold and macro analyst',
        markets: const ['gold', 'forex'],
        languages: const ['ar', 'en'],
        hint: 'Within a day',
        plans: [fakePlanRow(id: 'plan-lina', expertId: kLinaId, name: 'Gold desk')],
      ),
      fakeExpertRow(
        id: kOmarId,
        name: 'Omar Saleh',
        headline: 'FX majors trader',
        markets: const ['forex'],
        languages: const ['en'],
        plans: [fakePlanRow(id: 'plan-omar', expertId: kOmarId, name: 'FX majors', price: '19.00', trialDays: 7)],
      ),
      fakeExpertRow(
        id: kSaraId,
        name: 'Sara Nassar',
        headline: 'Risk coach',
        markets: const ['forex', 'indices'],
        languages: const ['en', 'fr'],
        plans: [
          fakePlanRow(id: 'plan-sara-year', expertId: kSaraId, name: 'Yearly', price: '150.00', interval: 'year'),
          fakePlanRow(id: 'plan-sara-month', expertId: kSaraId, name: 'Monthly', price: '15.00'),
        ],
      ),
    ];

/// `SubscriptionRead`
Map<String, Object?> fakeSubscriptionRow({
  String? id,
  String expertId = kLinaId,
  String expertName = 'Lina Haddad',
  String planId = 'plan-lina',
  String planName = 'Gold desk',
  String status = 'active',
  Map<String, bool> perks = const {'premium_posts': true, 'chat': true, 'signals_feed': false},
  DateTime? periodEnd,
  DateTime? nextChargeAt,
  DateTime? graceEndsAt,
  bool cancelAtPeriodEnd = false,
  DateTime? createdAt,
}) =>
    {
      'id': id ?? 'sub-$expertId',
      'expert': {'id': expertId, 'display_name': expertName, 'role': 'expert'},
      'plan': {'id': planId, 'name': planName},
      'status': status,
      'price': '29.00',
      'currency': 'USD',
      'interval': 'month',
      'perks': perks,
      'current_period_start': '2026-12-01T00:00:00Z',
      'current_period_end': (periodEnd ?? DateTime.utc(2027, 1, 12, 12)).toIso8601String(),
      'cancel_at_period_end': cancelAtPeriodEnd,
      'canceled_at': cancelAtPeriodEnd ? '2026-12-11T00:00:00Z' : null,
      'next_charge_at': nextChargeAt?.toIso8601String(),
      'grace_ends_at': graceEndsAt?.toIso8601String(),
      'ended_at': null,
      'payment_method': {'brand': 'visa', 'last4': '4242', 'behavior': 'succeeds'},
      'created_at': (createdAt ?? DateTime.utc(2026, 12, 1)).toIso8601String(),
      'invoices': const [],
    };

/// خبراء بالذاكرة (صفحات متل الخادم)
class FakeExpertsRepository implements ExpertsRepository {
  FakeExpertsRepository({List<Map<String, Object?>>? rows, this.pageSize = 20}) : rows = rows ?? fakeExpertRows();

  final List<Map<String, Object?>> rows;
  final int pageSize;
  final List<int> pageOffsets = [];
  final List<String> detailIds = [];

  /// الطلب الجاي بيفشل بهالخطأ (مرة وحدة)
  Object? failNext;

  /// بيوقّف الطلبات لحد ما يخلص (تحميل)
  Completer<void>? gate;

  Future<void> _wait() async {
    if (gate case final g?) await g.future;
    if (failNext case final error?) {
      failNext = null;
      throw error;
    }
  }

  @override
  Future<ApiPage<Expert>> page({required int offset}) async {
    pageOffsets.add(offset);
    await _wait();
    final items = rows.skip(offset).take(pageSize).map(expertCardOf).toList();
    return parseExpertsPage({'items': items, 'total': rows.length, 'limit': pageSize, 'offset': offset})!;
  }

  @override
  Future<Expert?> detail(String expertId) async {
    detailIds.add(expertId);
    await _wait();
    for (final r in rows) {
      if (r['id'] == expertId) return expertFromJson(Json(r));
    }
    return null;
  }
}

/// اشتراكات بالذاكرة. [grant] = الدفع نجح عالخادم (الـ webhook)
class FakeExpertSubscriptionsRepository implements ExpertSubscriptionsRepository {
  FakeExpertSubscriptionsRepository({List<Map<String, Object?>>? rows, DateTime Function()? clock})
      : rows = [...?rows],
        _clock = clock ?? (() => DateTime.utc(2026, 12, 11, 12));

  final List<Map<String, Object?>> rows;
  final DateTime Function() _clock;
  int mineCalls = 0;
  final List<String> checkoutPlanIds = [];
  final List<String> cancelIds = [];
  final List<String> resumeIds = [];

  /// `POST /subscriptions/checkout` بيفشل بهالخطأ
  Object? checkoutError;

  /// `GET /me/subscriptions` الجاي بيفشل
  Object? mineError;

  /// cancel / resume الجاي بيفشل
  Object? changeError;
  Completer<void>? checkoutGate;
  Completer<void>? mineGate;

  /// `checkout_url` بالجلسة الجاية (null = `checkout_path` بس عالخادم)
  String checkoutUrl = 'https://$kTestCheckoutHost/api/v1/pay/demo/chk-1';

  void grant(String expertId, {String status = 'active', String expertName = 'Lina Haddad', String planId = 'plan-lina'}) {
    rows.insert(
      0,
      fakeSubscriptionRow(
        id: 'sub-$expertId-${rows.length}',
        expertId: expertId,
        expertName: expertName,
        planId: planId,
        status: status,
        createdAt: _clock(),
      ),
    );
  }

  @override
  Future<List<ExpertSubscription>> mine() async {
    mineCalls++;
    if (mineGate case final g?) await g.future;
    if (mineError case final error?) {
      mineError = null;
      throw error;
    }
    return [
      for (final r in rows)
        if (expertSubscriptionFromJson(Json(r)) case final s?) s,
    ];
  }

  @override
  Future<CheckoutSession> checkout(String planId) async {
    checkoutPlanIds.add(planId);
    if (checkoutGate case final g?) await g.future;
    if (checkoutError case final error?) throw error;
    return checkoutSessionFromJson(
      Json({
        'checkout_id': 'chk-1',
        'checkout_url': checkoutUrl,
        'checkout_path': '/api/v1/pay/demo/chk-1',
        'status': 'open',
        // ساعة حقيقية: شاشة الدفع بتحسب المهلة من DateTime.now (بالاختبار وقت وهمي)
        'expires_at': DateTime.now().toUtc().add(const Duration(minutes: 30)).toIso8601String(),
      }),
      apiBaseUrl: 'https://api.test.invalid/api/v1',
    )!;
  }

  Map<String, Object?> _row(String id) =>
      rows.firstWhere((r) => r['id'] == id, orElse: () => throw const ApiException(ApiErrorKind.notFound, statusCode: 404));

  ExpertSubscription _change(String id, bool cancel) {
    if (changeError case final error?) {
      changeError = null;
      throw error;
    }
    final row = _row(id);
    row['cancel_at_period_end'] = cancel;
    row['canceled_at'] = cancel ? _clock().toIso8601String() : null;
    return expertSubscriptionFromJson(Json(row))!;
  }

  @override
  Future<ExpertSubscription> cancel(String subscriptionId) async {
    cancelIds.add(subscriptionId);
    return _change(subscriptionId, true);
  }

  @override
  Future<ExpertSubscription> resume(String subscriptionId) async {
    resumeIds.add(subscriptionId);
    return _change(subscriptionId, false);
  }
}
