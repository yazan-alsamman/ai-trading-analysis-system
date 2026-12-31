import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/custom_strategy_models.dart';

// R7d: استراتيجيات المستخدم عالخادم (§6f "Custom strategies (R7d Phase 1)").
// كلها JWT، كلفة 1 من 60 / دقيقة. Prompt 15: `/validate` (كلفة 2) مرة وحدة
// عند الحفظ بعد الفحص المحلي (مش أثناء الكتابة)، ومعرض المجتمع + النسخ منه.
// ولا log للعناوين أو التوكن.

abstract interface class CustomStrategiesRepository {
  /// `GET /custom-strategies/schema` → `catalog.builder` + `catalog.limits`
  Future<BuilderCatalog> schema();

  /// `GET /me/custom-strategies?limit&offset` (بلا تعريفات، الأقدم أولًا)
  Future<CustomStrategyPage> list({int limit = kCustomStrategiesPage, int offset = 0});

  /// `GET /me/custom-strategies/{id}` (`CustomStrategyRead`)
  Future<CustomStrategyDetail> get(String id);

  /// `POST /me/custom-strategies {name, kind: builder, definition, visibility?}` → 201
  /// ([visibility] null = افتراضي الخادم `private`)
  Future<CustomStrategyDetail> create({required String name, required BuilderDefinition definition, String? visibility});

  /// `PUT /me/custom-strategies/{id} {version, definition, name}`
  Future<CustomStrategyDetail> replace(String id, {required int version, required String name, required BuilderDefinition definition});

  /// `PATCH /me/custom-strategies/{id} {name}` (إعادة تسمية)
  Future<CustomStrategyDetail> rename(String id, String name);

  /// `DELETE /me/custom-strategies/{id}` → 204 (ما في استرجاع)
  Future<void> delete(String id);

  /// `POST /me/custom-strategies/{id}/clone` → 201 نسخة "<name> (copy)"
  Future<CustomStrategyDetail> duplicate(String id);

  /// Prompt 15: `PATCH /me/custom-strategies/{id} {visibility}` (403 للمتداول)
  Future<CustomStrategyDetail> setVisibility(String id, String visibility);

  /// Prompt 15: `POST /custom-strategies/validate {kind: builder, definition, id?}` →
  /// دائمًا 200 `{valid, errors[], history}`
  Future<StrategyValidation> validate(BuilderDefinition definition, {String? id});

  /// Prompt 15: `GET /custom-strategies/public?limit&offset` (الأحدث تعديلًا أولًا)
  Future<PublicStrategyPage> publicList({int limit = kPublicStrategiesPage, int offset = 0});

  /// Prompt 15: `POST /custom-strategies/public/{id}/clone` → 201 نسختك الخاصة (400 = الحد)
  Future<CustomStrategyDetail> clonePublic(String id);
}

/// صفحة المعرض (الخادم: 1–100، الافتراضي 20)
const int kPublicStrategiesPage = 20;

/// الصفحة (الخادم ≤ 100؛ حد المتداول 5 والباقي 50 = صفحة وحدة بتكفّي)
const int kCustomStrategiesPage = 50;

final class ApiCustomStrategiesRepository implements CustomStrategiesRepository {
  ApiCustomStrategiesRepository(this._client);

  final ApiClient _client;

  static const String _base = '/me/custom-strategies';

  static String _path(String id) => '$_base/${Uri.encodeComponent(id)}';

  static CustomStrategyDetail _detail(Object? raw) =>
      CustomStrategyDetail.fromJson(raw) ?? (throw const ApiException(ApiErrorKind.server, message: 'bad custom strategy'));

  @override
  Future<BuilderCatalog> schema() => _client.get(
        '/custom-strategies/schema',
        decode: (raw) => BuilderCatalog.fromJson(raw) ?? (throw const ApiException(ApiErrorKind.server, message: 'bad schema')),
      );

  @override
  Future<CustomStrategyPage> list({int limit = kCustomStrategiesPage, int offset = 0}) => _client.get(
        _base,
        query: {'limit': limit, 'offset': offset},
        decode: CustomStrategyPage.fromJson,
      );

  @override
  Future<CustomStrategyDetail> get(String id) => _client.get(_path(id), decode: _detail);

  @override
  Future<CustomStrategyDetail> create({required String name, required BuilderDefinition definition, String? visibility}) =>
      _client.post(
        _base,
        body: {'name': name, 'kind': 'builder', 'definition': definition.toJson(), if (visibility != null) 'visibility': visibility},
        decode: _detail,
      );

  @override
  Future<CustomStrategyDetail> replace(String id, {required int version, required String name, required BuilderDefinition definition}) =>
      _client.put(
        _path(id),
        body: {'version': version, 'definition': definition.toJson(), 'name': name},
        decode: _detail,
      );

  @override
  Future<CustomStrategyDetail> rename(String id, String name) => _client.patch(_path(id), body: {'name': name}, decode: _detail);

  @override
  Future<void> delete(String id) => _client.delete(_path(id), decode: (_) {});

  @override
  Future<CustomStrategyDetail> duplicate(String id) => _client.post('${_path(id)}/clone', decode: _detail);

  @override
  Future<CustomStrategyDetail> setVisibility(String id, String visibility) =>
      _client.patch(_path(id), body: {'visibility': visibility}, decode: _detail);

  @override
  Future<StrategyValidation> validate(BuilderDefinition definition, {String? id}) => _client.post(
        '/custom-strategies/validate',
        body: {'kind': 'builder', 'definition': definition.toJson(), if (id != null) 'id': id},
        decode: StrategyValidation.fromJson,
      );

  @override
  Future<PublicStrategyPage> publicList({int limit = kPublicStrategiesPage, int offset = 0}) => _client.get(
        '/custom-strategies/public',
        query: {'limit': limit, 'offset': offset},
        decode: PublicStrategyPage.fromJson,
      );

  @override
  Future<CustomStrategyDetail> clonePublic(String id) =>
      _client.post('/custom-strategies/public/${Uri.encodeComponent(id)}/clone', decode: _detail);
}

final customStrategiesRepositoryProvider = Provider<CustomStrategiesRepository>(
  (ref) => ApiCustomStrategiesRepository(ref.watch(apiClientProvider)),
);
