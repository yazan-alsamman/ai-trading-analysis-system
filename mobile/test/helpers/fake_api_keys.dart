import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/api_keys/data/api_keys_repository.dart';
import 'package:trading_app/features/api_keys/models/api_key_models.dart';

// Prompt 22: مفاتيح API بالذاكرة (ولا شبكة). الأشكال من `backend/app/schemas/api_keys.py`.
// المفتاح الكامل وهمي ([kFakeApiSecret]) وما بينطبع بأي رسالة اختبار.

/// مفتاح كامل وهمي (مش حقيقي)
const String kFakeApiSecret = 'tk_testpref_FAKEsecretFAKEsecret';

/// `ApiKeyRead`
Map<String, Object?> apiKeyJson({
  String id = 'k-1',
  String name = 'Analysis bot',
  String prefix = 'ab12cd34',
  List<String> scopes = const ['market:read', 'signals:read'],
  String? expiresAt = '2099-03-01T00:00:00Z',
  String? lastUsedAt = '2026-12-20T14:05:00Z',
  String? revokedAt,
  String createdAt = '2026-12-01T09:00:00Z',
}) =>
    {
      'id': id,
      'name': name,
      'prefix': prefix,
      'scopes': scopes,
      'rate_limit_per_minute': null,
      'expires_at': expiresAt,
      'last_used_at': lastUsedAt,
      'revoked_at': revokedAt,
      'revoked': revokedAt != null,
      'created_at': createdAt,
    };

/// `GET /me/api-keys/scopes` (نفس ترتيب `Scope` بالخادم)
List<Map<String, Object?>> scopesJson({bool admin = false}) => [
      for (final (scope, adminOnly) in [
        ('market:read', false),
        ('indicators:read', false),
        ('strategies:read', false),
        ('signals:read', false),
        ('stream', false),
        ('backtests:read', false),
        ('news:read', false),
        ('news:write', true),
        ('triad:write', true),
        ('apex:write', true),
      ])
        {'scope': scope, 'description': 'Server text for $scope', 'admin_only': adminOnly, 'grantable': !adminOnly || admin},
    ];

/// `ApiKeyUsageDay` × 7 (الأقدم أولًا)
List<Map<String, Object?>> usageJson() => [
      for (var i = 0; i < 7; i++) {'date': '2026-12-${(14 + i).toString().padLeft(2, '0')}', 'requests': i * 10, 'rejected': i == 6 ? 3 : 0},
    ];

class FakeApiKeysRepository implements ApiKeysRepository {
  FakeApiKeysRepository({List<Map<String, Object?>>? keys}) : keys = keys ?? [];

  final List<Map<String, Object?>> keys;
  Object? listError;
  Object? scopesError;
  Object? createError;
  Object? renameError;
  Object? revokeError;
  Object? usageError;
  bool admin = false;

  final List<String> calls = [];
  final List<Map<String, Object?>> created = [];
  int _next = 10;

  @override
  Future<List<ApiKeyInfo>> list() async {
    calls.add('list');
    if (listError case final e?) throw e;
    return [for (final k in keys) ApiKeyInfo.fromJson(k)!];
  }

  @override
  Future<List<ApiKeyScope>> scopes() async {
    calls.add('scopes');
    if (scopesError case final e?) throw e;
    return [for (final s in scopesJson(admin: admin)) ApiKeyScope.fromJson(s)!];
  }

  @override
  Future<ApiKeyCreated> create({required String name, required List<String> scopes, int? expiresInDays}) async {
    calls.add('create');
    if (createError case final e?) throw e;
    created.add({'name': name, 'scopes': scopes, if (expiresInDays != null) 'expires_in_days': expiresInDays});
    final row = apiKeyJson(id: 'k-${_next++}', name: name, prefix: 'testpref', scopes: scopes, lastUsedAt: null, createdAt: '2026-12-21T10:00:00Z');
    keys.insert(0, row);
    return ApiKeyCreated.fromJson({...row, 'key': kFakeApiSecret});
  }

  @override
  Future<ApiKeyInfo> rename(String id, String name) async {
    calls.add('rename:$id');
    if (renameError case final e?) throw e;
    final i = keys.indexWhere((k) => k['id'] == id);
    keys[i] = {...keys[i], 'name': name};
    return ApiKeyInfo.fromJson(keys[i])!;
  }

  @override
  Future<void> revoke(String id) async {
    calls.add('revoke:$id');
    if (revokeError case final e?) throw e;
    final i = keys.indexWhere((k) => k['id'] == id);
    if (i < 0) throw const ApiException(ApiErrorKind.notFound, statusCode: 404);
    keys[i] = {...keys[i], 'revoked_at': '2026-12-21T11:00:00Z', 'revoked': true};
  }

  @override
  Future<List<ApiKeyUsageDay>> usage(String id) async {
    calls.add('usage:$id');
    if (usageError case final e?) throw e;
    return [for (final d in usageJson()) ApiKeyUsageDay.fromJson(d)!];
  }
}
