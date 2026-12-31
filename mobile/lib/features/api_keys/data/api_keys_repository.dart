import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/api_key_models.dart';

// Prompt 22: `/me/api-keys` (JWT بس؛ مفتاح ما بيدير مفاتيح). ولا log للأجسام:
// رد الإنشاء فيه المفتاح الكامل.

abstract interface class ApiKeysRepository {
  /// `GET /me/api-keys` (الأحدث أولًا، مع الملغاة)
  Future<List<ApiKeyInfo>> list();

  /// `GET /me/api-keys/scopes`
  Future<List<ApiKeyScope>> scopes();

  /// `POST /me/api-keys {name, scopes, expires_in_days?}` → 201 مع المفتاح مرة وحدة
  Future<ApiKeyCreated> create({required String name, required List<String> scopes, int? expiresInDays});

  /// `PATCH /me/api-keys/{id} {name}` (409 = ملغى)
  Future<ApiKeyInfo> rename(String id, String name);

  /// `DELETE /me/api-keys/{id}` → 204 (فوري ونهائي)
  Future<void> revoke(String id);

  /// `GET /me/api-keys/{id}/usage`: آخر 7 أيام UTC، الأقدم أولًا
  Future<List<ApiKeyUsageDay>> usage(String id);
}

final class ApiApiKeysRepository implements ApiKeysRepository {
  ApiApiKeysRepository(this._client);

  final ApiClient _client;

  static const String _base = '/me/api-keys';

  static String _path(String id) => '$_base/${Uri.encodeComponent(id)}';

  static List<T> _list<T extends Object>(Object? raw, T? Function(Object?) parse) =>
      raw is List ? mapValid(raw, parse) : <T>[];

  static ApiKeyInfo _info(Object? raw) =>
      ApiKeyInfo.fromJson(raw) ?? (throw const ApiException(ApiErrorKind.server, message: 'bad api key'));

  @override
  Future<List<ApiKeyInfo>> list() => _client.get(_base, decode: (raw) => _list(raw, ApiKeyInfo.fromJson));

  @override
  Future<List<ApiKeyScope>> scopes() => _client.get('$_base/scopes', decode: (raw) => _list(raw, ApiKeyScope.fromJson));

  @override
  Future<ApiKeyCreated> create({required String name, required List<String> scopes, int? expiresInDays}) => _client.post(
        _base,
        body: {'name': name, 'scopes': scopes, if (expiresInDays != null) 'expires_in_days': expiresInDays},
        decode: ApiKeyCreated.fromJson,
      );

  @override
  Future<ApiKeyInfo> rename(String id, String name) => _client.patch(_path(id), body: {'name': name}, decode: _info);

  @override
  Future<void> revoke(String id) => _client.delete(_path(id), decode: (_) {});

  @override
  Future<List<ApiKeyUsageDay>> usage(String id) =>
      _client.get('${_path(id)}/usage', decode: (raw) => _list(raw, ApiKeyUsageDay.fromJson));
}

final apiKeysRepositoryProvider = Provider<ApiKeysRepository>(
  (ref) => ApiApiKeysRepository(ref.watch(apiClientProvider)),
);
