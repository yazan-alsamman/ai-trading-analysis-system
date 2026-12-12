import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/expert_plan.dart';
import 'experts_repository.dart';

// ═══════════════════════════════════════════════════════════
// لوحة الخبير (R6c، قرار 2026-12-11): بيانات الخبير الداخل، قراءة بس
// ═══════════════════════════════════════════════════════════
//
// `GET /me/plans` → خططه كلها (الموقوفة كمان، `is_active`). التعديل (الملف، الخطط،
// الأرباح) بيضل بـ Expert Studio عالويب (D6 11): التطبيق ما بيبعت PUT / POST / PATCH.
// ما في مسار بيعرض **مشتركي** الخبير بالعقد (بس `/admin/subscriptions` للأدمن
// و `/me/earnings` = فواتير): اللوحة بتعرض عددهم بس (`subscribers_count`).

abstract interface class ExpertStudioRepository {
  /// خططك (الأرخص أول)، الموقوفة معها
  Future<List<ExpertPlan>> myPlans();
}

final class ApiExpertStudioRepository implements ExpertStudioRepository {
  ApiExpertStudioRepository(this._client);

  final ApiClient _client;

  @override
  Future<List<ExpertPlan>> myPlans() => _client.get<List<ExpertPlan>>(
        '/me/plans',
        decode: (raw) => raw is List
            ? (mapValid(
                [for (final r in raw) if (Json.from(r) case final j?) j],
                (j) => expertPlanFromJson(j, includeInactive: true),
              )..sort((a, b) => a.price.compareTo(b.price)))
            : (throw const ApiException(ApiErrorKind.server, message: 'Plans not readable')),
      );
}

final expertStudioRepositoryProvider = Provider<ExpertStudioRepository>((ref) {
  ref.watch(cacheOwnerProvider);
  return ApiExpertStudioRepository(ref.watch(apiClientProvider));
});

/// خطط الخبير الداخل (اللوحة)
final ownPlansProvider = FutureProvider.autoDispose<List<ExpertPlan>>(
  (ref) => ref.watch(expertStudioRepositoryProvider).myPlans(),
);

/// Expert Studio عالويب: نفس أصل عنوان الـ API (`https://triad.blog/api/v1` →
/// `https://triad.blog/expert-studio`، مسار الويب `web/src/app/router.tsx`).
/// null = العنوان مش https/http (ما في رابط).
Uri? expertStudioWebUri(String apiBaseUrl) {
  final base = Uri.tryParse(apiBaseUrl.trim());
  if (base == null || base.host.isEmpty) return null;
  final scheme = base.scheme.toLowerCase();
  if (scheme != 'https' && scheme != 'http') return null;
  return Uri(scheme: scheme, host: base.host, port: base.hasPort ? base.port : null, path: '/expert-studio');
}

final expertStudioWebUriProvider = Provider<Uri?>((ref) => expertStudioWebUri(ref.watch(apiConfigProvider).baseUrl));
