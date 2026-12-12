import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/expert_subscriber.dart';
import '../models/expert_subscription.dart';

// ═══════════════════════════════════════════════════════════
// R6e: مشتركين الخبير - `GET /me/subscribers?status&limit&offset`
// ═══════════════════════════════════════════════════════════
//
// للخبير بس (403 لغيره → [ExpertSubscribersForbiddenException]). `status`
// اختياري (بدونه = الكل)، `limit` 1–100 (منبعت 50)، `offset` ≥ 0. الأحدث أول.
// الجواب `{items, total, limit, offset}`. ما بينحفظ offline.

/// 403: الحساب مش خبير (أو ما عاد خبير)
final class ExpertSubscribersForbiddenException implements Exception {
  const ExpertSubscribersForbiddenException();
}

/// صفحة: العناصر الصالحة + وين بتبلّش الجاية (من عدد الخام، حتى عنصر انتشل
/// ما يعيد طلب نفس العناصر)
@immutable
final class ExpertSubscribersPage {
  const ExpertSubscribersPage({required this.items, required this.total, required this.nextOffset});

  final List<ExpertSubscriber> items;
  final int total;
  final int nextOffset;

  bool get hasMore => nextOffset < total;
}

abstract interface class ExpertSubscribersRepository {
  /// [status] null = الكل (ما في `status` بالطلب)
  Future<ExpertSubscribersPage> page({SubscriptionStatus? status, required int offset});
}

/// الطلب: `status` بس لما في فلتر، `limit` بين 1 و100، `offset` مش سالب
Map<String, Object?> expertSubscribersQuery({SubscriptionStatus? status, required int limit, required int offset}) => {
      if (status != null) 'status': status.apiValue,
      'limit': limit.clamp(1, 100),
      'offset': offset < 0 ? 0 : offset,
    };

/// `Page[ExpertSubscriberRead]` → صفحة. null = الجسم مش صفحة.
ExpertSubscribersPage? expertSubscribersPageFromJson(Object? raw) {
  final json = Json.from(raw);
  final list = json?.raw['items'];
  if (json == null || list is! List) return null;
  final offset = json.integer('offset') ?? 0;
  return ExpertSubscribersPage(
    items: mapValid(json.objects('items'), expertSubscriberFromJson),
    total: json.integer('total') ?? offset + list.length,
    nextOffset: offset + list.length,
  );
}

final class ApiExpertSubscribersRepository implements ExpertSubscribersRepository {
  ApiExpertSubscribersRepository(this._client, {this.pageSize = 50});

  static const path = '/me/subscribers';

  final ApiClient _client;
  final int pageSize;

  @override
  Future<ExpertSubscribersPage> page({SubscriptionStatus? status, required int offset}) async {
    try {
      return await _client.get<ExpertSubscribersPage>(
        path,
        query: expertSubscribersQuery(status: status, limit: pageSize, offset: offset),
        decode: (raw) =>
            expertSubscribersPageFromJson(raw) ??
            (throw const ApiException(ApiErrorKind.server, message: 'Subscribers not readable')),
      );
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.forbidden) throw const ExpertSubscribersForbiddenException();
      rethrow;
    }
  }
}

/// حساب تاني = مستودع جديد
final expertSubscribersRepositoryProvider = Provider<ExpertSubscribersRepository>((ref) {
  ref.watch(cacheOwnerProvider);
  return ApiExpertSubscribersRepository(ref.watch(apiClientProvider));
});
