import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/custom_strategy_models.dart';

// R7d: استراتيجيات المستخدم عالخادم (§6f "Custom strategies (R7d Phase 1)").
// كلها JWT، كلفة 1 من 60 / دقيقة. `/validate` (كلفة 2) ما منستعملو: 422 عند
// الحفظ بيرجّع نفس المسارات. ولا log للعناوين أو التوكن.

abstract interface class CustomStrategiesRepository {
  /// `GET /custom-strategies/schema` → `catalog.builder` + `catalog.limits`
  Future<BuilderCatalog> schema();

  /// `GET /me/custom-strategies?limit&offset` (بلا تعريفات، الأقدم أولًا)
  Future<CustomStrategyPage> list({int limit = kCustomStrategiesPage, int offset = 0});

  /// `GET /me/custom-strategies/{id}` (`CustomStrategyRead`)
  Future<CustomStrategyDetail> get(String id);

  /// `POST /me/custom-strategies {name, kind: builder, definition}` → 201
  Future<CustomStrategyDetail> create({required String name, required BuilderDefinition definition});

  /// `PUT /me/custom-strategies/{id} {version, definition, name}`
  Future<CustomStrategyDetail> replace(String id, {required int version, required String name, required BuilderDefinition definition});

  /// `PATCH /me/custom-strategies/{id} {name}` (إعادة تسمية)
  Future<CustomStrategyDetail> rename(String id, String name);

  /// `DELETE /me/custom-strategies/{id}` → 204 (ما في استرجاع)
  Future<void> delete(String id);

  /// `POST /me/custom-strategies/{id}/clone` → 201 نسخة "<name> (copy)"
  Future<CustomStrategyDetail> duplicate(String id);
}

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
  Future<CustomStrategyDetail> create({required String name, required BuilderDefinition definition}) => _client.post(
        _base,
        body: {'name': name, 'kind': 'builder', 'definition': definition.toJson()},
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
}

final customStrategiesRepositoryProvider = Provider<CustomStrategiesRepository>(
  (ref) => ApiCustomStrategiesRepository(ref.watch(apiClientProvider)),
);
