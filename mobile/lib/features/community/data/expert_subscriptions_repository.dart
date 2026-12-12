import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/expert_plan.dart';
import '../models/expert_subscription.dart';

// ═══════════════════════════════════════════════════════════
// اشتراكات الخبراء (R8): الخادم دايمًا (docs/subscriptions.md)
// ═══════════════════════════════════════════════════════════
//
// - الحالة: `GET /me/subscriptions` (الأحدث أول) = المصدر الوحيد، ولا مرة
//   رابط صفحة الدفع لحاله.
// - الدفع: `POST /subscriptions/checkout {plan_id}` **بدون `return_url`** (رابط
//   التطبيق = 422) → صفحة الدفع التجريبية تبع الخادم بـ WebView. التطبيق ما
//   بيشوف ولا بيخزّن بيانات بطاقة، وما بيسجّل (log) رابط الصفحة أبدًا.
// - إلغاء = بآخر الفترة (`/cancel`)؛ رجوع عنه قبل آخرها (`/resume`).

abstract interface class ExpertSubscriptionsRepository {
  /// اشتراكاتك، الأحدث أول (عنصر ما بينقرا بينشال)
  Future<List<ExpertSubscription>> mine();

  /// بيفتح جلسة دفع لـ [planId]. 404 خطة مش موجودة / موقوفة، 400 خطتك إنت،
  /// 409 مشترك أصلًا عند هالخبير.
  Future<CheckoutSession> checkout(String planId);

  /// إلغاء بآخر الفترة (الوصول بيضل لآخرها). 409 = انتهى أصلًا.
  Future<ExpertSubscription> cancel(String subscriptionId);

  /// رجوع عن الإلغاء قبل آخر الفترة. 409 = انتهى أصلًا.
  Future<ExpertSubscription> resume(String subscriptionId);
}

/// جلسة دفع مفتوحة (`CheckoutRead`). [toString] ما بيطبع الرابط أبدًا (ممكن
/// يكون فيه معرّف بيفتح الصفحة).
@immutable
final class CheckoutSession {
  const CheckoutSession({required this.id, required this.uri, required this.expiresAt});

  final String id;

  /// صفحة الدفع: `checkout_url` من الخادم، أو عنوان الـ API + `checkout_path`
  final Uri uri;

  /// بعد 30 دقيقة الجلسة بتنتهي
  final DateTime expiresAt;

  @override
  String toString() => 'CheckoutSession($id)';
}

/// رابط http/https مع host، غير هيك null
Uri? _webUri(String? value) {
  final uri = value == null ? null : Uri.tryParse(value.trim());
  if (uri == null || uri.host.isEmpty) return null;
  final scheme = uri.scheme.toLowerCase();
  return scheme == 'https' || scheme == 'http' ? uri : null;
}

/// رابط صفحة الدفع: `checkout_url` (مطلق، الخادم بيفضّله) أولًا؛ ناقص أو مش
/// http/https → أصل عنوان الـ API ([apiBaseUrl]) + `checkout_path` (لازم يبلّش
/// بـ `/`). ولا مرة من شي تاني (إيميل، رابط برّا الاستجابة). null = ما في رابط.
Uri? checkoutUriFrom(Json json, {required String apiBaseUrl}) {
  final absolute = _webUri(json.string('checkout_url'));
  if (absolute != null) return absolute;
  final path = json.string('checkout_path')?.trim();
  final base = _webUri(apiBaseUrl);
  if (path == null || base == null || !path.startsWith('/') || path.startsWith('//')) return null;
  final relative = Uri.tryParse(path);
  if (relative == null || relative.hasScheme || relative.hasAuthority) return null;
  return Uri(
    scheme: base.scheme,
    host: base.host,
    port: base.hasPort ? base.port : null,
    path: relative.path,
    query: relative.hasQuery ? relative.query : null,
  );
}

/// `CheckoutRead` → جلسة (null = ناقصة)
CheckoutSession? checkoutSessionFromJson(Json json, {required String apiBaseUrl}) {
  final id = json.string('checkout_id')?.trim();
  final uri = checkoutUriFrom(json, apiBaseUrl: apiBaseUrl);
  final expiresAt = json.dateTime('expires_at');
  if (id == null || id.isEmpty || uri == null || expiresAt == null) return null;
  return CheckoutSession(id: id, uri: uri, expiresAt: expiresAt);
}

/// `SubscriptionRead` → domain (null لو ناقص)
ExpertSubscription? expertSubscriptionFromJson(Json json) {
  final id = json.string('id');
  final expert = json.object('expert');
  final expertId = expert?.string('id');
  final expertName = expert?.string('display_name')?.trim();
  final plan = json.object('plan');
  final planId = plan?.string('id');
  final status = SubscriptionStatus.fromApi(json.string('status'));
  final price = json.number('price');
  final currency = json.string('currency');
  final interval = switch (json.string('interval')) {
    'month' => PlanInterval.month,
    'year' => PlanInterval.year,
    _ => null,
  };
  final periodEnd = json.dateTime('current_period_end');
  final createdAt = json.dateTime('created_at');
  if (id == null ||
      expertId == null ||
      expertName == null ||
      planId == null ||
      status == null ||
      price == null ||
      currency == null ||
      interval == null ||
      periodEnd == null ||
      createdAt == null) {
    return null;
  }
  final perks = json.object('perks');
  return ExpertSubscription(
    id: id,
    expertId: expertId,
    expertName: expertName,
    planId: planId,
    planName: plan?.string('name')?.trim() ?? '',
    status: status,
    price: price,
    currency: currency,
    interval: interval,
    perks: {
      if (perks != null)
        for (final e in perks.raw.entries)
          if (e.value is bool) e.key: e.value! as bool,
    },
    currentPeriodEnd: periodEnd,
    createdAt: createdAt,
    cancelAtPeriodEnd: json.boolean('cancel_at_period_end') ?? false,
    canceledAt: json.dateTime('canceled_at'),
    nextChargeAt: json.dateTime('next_charge_at'),
    graceEndsAt: json.dateTime('grace_ends_at'),
    endedAt: json.dateTime('ended_at'),
  );
}

final class ApiExpertSubscriptionsRepository implements ExpertSubscriptionsRepository {
  ApiExpertSubscriptionsRepository(this._client, {required this.apiBaseUrl});

  final ApiClient _client;

  /// عنوان الـ API (للـ `checkout_path` بس إذا `checkout_url` ناقص)
  final String apiBaseUrl;

  static String _id(String id) => Uri.encodeComponent(id);

  @override
  Future<List<ExpertSubscription>> mine() => _client.get<List<ExpertSubscription>>(
        '/me/subscriptions',
        decode: (raw) => raw is List
            ? [
                for (final item in raw)
                  if (Json.from(item) case final json?)
                    if (expertSubscriptionFromJson(json) case final s?) s,
              ]
            : throw const ApiException(ApiErrorKind.server, message: 'Subscriptions not readable'),
      );

  @override
  Future<CheckoutSession> checkout(String planId) => _client.post<CheckoutSession>(
        '/subscriptions/checkout',
        // بدون return_url: الخادم بيرجع على صفحة النتيجة تبعه (`/pay/demo/{id}/done`)
        body: {'plan_id': planId},
        decode: (raw) => switch (Json.from(raw)) {
          final json? => checkoutSessionFromJson(json, apiBaseUrl: apiBaseUrl),
          null => null,
        } ??
            (throw const ApiException(ApiErrorKind.server, message: 'Checkout not readable')),
      );

  @override
  Future<ExpertSubscription> cancel(String subscriptionId) =>
      _client.post<ExpertSubscription>('/me/subscriptions/${_id(subscriptionId)}/cancel', decode: _decode);

  @override
  Future<ExpertSubscription> resume(String subscriptionId) =>
      _client.post<ExpertSubscription>('/me/subscriptions/${_id(subscriptionId)}/resume', decode: _decode);

  static ExpertSubscription _decode(Object? raw) => switch (Json.from(raw)) {
        final json? => expertSubscriptionFromJson(json),
        null => null,
      } ??
      (throw const ApiException(ApiErrorKind.server, message: 'Subscription not readable'));
}

/// حساب تاني = مستودع جديد
final expertSubscriptionsRepositoryProvider = Provider<ExpertSubscriptionsRepository>((ref) {
  ref.watch(cacheOwnerProvider);
  return ApiExpertSubscriptionsRepository(
    ref.watch(apiClientProvider),
    apiBaseUrl: ref.watch(apiConfigProvider).baseUrl,
  );
});
