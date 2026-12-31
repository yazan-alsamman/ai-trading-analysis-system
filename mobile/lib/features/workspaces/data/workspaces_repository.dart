import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../../../core/network/api_providers.dart';
import '../models/workspace.dart';

// `/me/workspaces` (docs/workspaces.md، backend/app/api/v1/workspaces.py). JWT
// بس. التطبيق بيستعمل:
//   GET /me/workspaces          → [WorkspaceSummary] بترتيب التبويبات (ما بتكون
//                                 فاضية: الخادم بيعمل الافتراضية)
//   GET /me/workspaces/{id}     → WorkspaceRead (الـ state كامل + version)
//   PUT /me/workspaces/{id}     {state, version} → WorkspaceRead (version + 1)؛
//                                 409 = نسخة قديمة (`current_version`)
// الإنشاء والنسخ والترتيب والحذف والمشاركة عالويب بس.

abstract interface class WorkspacesRepository {
  Future<List<WorkspaceSummary>> list();
  Future<Workspace> get(String id);

  /// [version] = النسخة يلي عدّلنا عليها (409 [ApiErrorKind.conflict] إذا تغيّرت)
  Future<Workspace> put(String id, {required Map<String, Object?> state, required int version});
}

final class ApiWorkspacesRepository implements WorkspacesRepository {
  ApiWorkspacesRepository(this._client);

  final ApiClient _client;

  static String _path(String id) => '/me/workspaces/${Uri.encodeComponent(id)}';

  static Workspace _workspace(Object? raw) =>
      Workspace.fromJson(raw) ?? (throw const ApiException(ApiErrorKind.server, message: 'bad workspace'));

  @override
  Future<List<WorkspaceSummary>> list() => _client.get(
        '/me/workspaces',
        decode: (raw) => mapValid([
          for (final item in (raw is List ? raw : const []))
            if (Json.from(item) case final json?) json,
        ], WorkspaceSummary.fromJson),
      );

  @override
  Future<Workspace> get(String id) => _client.get(_path(id), decode: _workspace);

  @override
  Future<Workspace> put(String id, {required Map<String, Object?> state, required int version}) =>
      _client.put(_path(id), body: {'state': state, 'version': version}, decode: _workspace);
}

/// نسخة جديدة لكل حساب
final workspacesRepositoryProvider = Provider<WorkspacesRepository>((ref) {
  ref.watch(cacheOwnerProvider);
  return ApiWorkspacesRepository(ref.watch(apiClientProvider));
});
