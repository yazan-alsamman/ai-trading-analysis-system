import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../../community/data/experts_repository.dart';
import '../../community/models/expert_plan.dart';
import '../models/studio_models.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-EXPERT-STUDIO: استوديو الخبير جوّا التطبيق (الخبير بس؛ غيره = 403)
// ═══════════════════════════════════════════════════════════
//
//   GET  /me/expert-profile         → ExpertProfileRead (404 لحد ما ينعمل)
//   PUT  /me/expert-profile         ExpertProfileIn (كل الحقول؛ أول PUT بيعمله)
//   GET  /me/plans                  → [PlanRead] (الموقوفة كمان)
//   POST /me/plans                  PlanIn → 201 (409 "At most 3 active plans"؛
//                                   404 "Create your expert profile first")
//   PATCH /me/plans/{id}            PlanUpdate (ولا currency ولا interval؛ 409 متل فوق)
//   DELETE /me/plans/{id}           → 204 (إيقاف: الخطط ما بتنحذف)
//   GET  /me/earnings               → EarningsRead (مبالغ تجريبية)
// الأخطاء نص إنجليزي بلا `detail.code`: الشاشات بتعرض نصها من النوع والرمز.

abstract interface class StudioRepository {
  /// null = ما في ملف لسّا (404)
  Future<ExpertOwnProfile?> profile();
  Future<ExpertOwnProfile> saveProfile(ExpertOwnProfile profile);

  /// كل الخطط، الأرخص أول (الموقوفة معها)
  Future<List<ExpertPlan>> plans();
  Future<ExpertPlan> createPlan(PlanDraft draft);

  /// [changes] = `PlanDraft.patchBody` (فاضي = ما في طلب)
  Future<ExpertPlan> updatePlan(String id, Map<String, Object?> changes);
  Future<void> deactivatePlan(String id);
  Future<ExpertEarnings> earnings();
}

final class ApiStudioRepository implements StudioRepository {
  ApiStudioRepository(this._client);

  final ApiClient _client;

  static String _plan(String id) => '/me/plans/${Uri.encodeComponent(id)}';

  static Never _bad(String what) => throw ApiException(ApiErrorKind.server, message: '$what not readable');

  static ExpertPlan _decodePlan(Object? raw) {
    final json = Json.from(raw);
    return (json == null ? null : expertPlanFromJson(json, includeInactive: true)) ?? _bad('Plan');
  }

  static ExpertOwnProfile _decodeProfile(Object? raw) => ExpertOwnProfile.fromJson(raw) ?? _bad('Profile');

  @override
  Future<ExpertOwnProfile?> profile() async {
    try {
      return await _client.get('/me/expert-profile', decode: _decodeProfile);
    } on ApiException catch (e) {
      if (e.kind == ApiErrorKind.notFound) return null;
      rethrow;
    }
  }

  @override
  Future<ExpertOwnProfile> saveProfile(ExpertOwnProfile profile) =>
      _client.put('/me/expert-profile', body: profile.toJson(), decode: _decodeProfile);

  @override
  Future<List<ExpertPlan>> plans() => _client.get(
        '/me/plans',
        decode: (raw) => raw is List
            ? (mapValid(
                [for (final r in raw) if (Json.from(r) case final j?) j],
                (j) => expertPlanFromJson(j, includeInactive: true),
              )..sort((a, b) => a.price.compareTo(b.price)))
            : _bad('Plans'),
      );

  @override
  Future<ExpertPlan> createPlan(PlanDraft draft) => _client.post('/me/plans', body: draft.createBody(), decode: _decodePlan);

  @override
  Future<ExpertPlan> updatePlan(String id, Map<String, Object?> changes) =>
      _client.patch(_plan(id), body: changes, decode: _decodePlan);

  @override
  Future<void> deactivatePlan(String id) => _client.delete<void>(_plan(id), decode: (_) {});

  @override
  Future<ExpertEarnings> earnings() =>
      _client.get('/me/earnings', decode: (raw) => ExpertEarnings.fromJson(raw) ?? _bad('Earnings'));
}

/// نسخة جديدة لكل حساب
final studioRepositoryProvider = Provider<StudioRepository>((ref) {
  ref.watch(cacheOwnerProvider);
  return ApiStudioRepository(ref.watch(apiClientProvider));
});
