import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_exception.dart';
import '../data/api_keys_repository.dart';
import '../models/api_key_models.dart';

// ═══════════════════════════════════════════════════════════
// Prompt 22: مفاتيح API. الحالة فيها [ApiKeyInfo] بس (بلا المفتاح الكامل):
// [ApiKeysNotifier.create] بيرجّع [ApiKeyCreated] للمنادي (نافذة العرض) وما
// بيخزّنه. بلا اتصال = ولا طلب (نفس شكل خطأ الشبكة).
// ═══════════════════════════════════════════════════════════

void _requireOnline(Ref ref) {
  if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
    throw const ApiException(ApiErrorKind.network, message: 'Offline');
  }
}

/// مفاتيحي (`GET /me/api-keys`، الأحدث أولًا)
class ApiKeysNotifier extends AutoDisposeAsyncNotifier<List<ApiKeyInfo>> {
  ApiKeysRepository get _repo => ref.read(apiKeysRepositoryProvider);

  @override
  Future<List<ApiKeyInfo>> build() async {
    ref.watch(cacheOwnerProvider);
    final repo = ref.watch(apiKeysRepositoryProvider);
    _requireOnline(ref);
    return repo.list();
  }

  /// سحب للتحديث: الخطأ بيوصل للمنادي (القائمة بتضل)
  Future<void> refresh() async {
    _requireOnline(ref);
    state = AsyncData(await _repo.list());
  }

  /// إنشاء: المفتاح الجديد بيصير أول القائمة (بلا المفتاح الكامل). الرد كامل
  /// بيرجع للمنادي بس (نافذة العرض مرة وحدة).
  Future<ApiKeyCreated> create({required String name, required List<String> scopes, int? expiresInDays}) async {
    _requireOnline(ref);
    final created = await _repo.create(name: name.trim(), scopes: scopes, expiresInDays: expiresInDays);
    final current = state.valueOrNull ?? const <ApiKeyInfo>[];
    state = AsyncData([created.info, for (final k in current) if (k.id != created.info.id) k]);
    return created;
  }

  Future<ApiKeyInfo> rename(String id, String name) async {
    _requireOnline(ref);
    final saved = await _repo.rename(id, name.trim());
    _replace(saved);
    return saved;
  }

  /// إلغاء نهائي (`DELETE`): بيضل بالقائمة «ملغى» متل ما الخادم بيرجعه
  Future<void> revoke(String id) async {
    _requireOnline(ref);
    try {
      await _repo.revoke(id);
    } on ApiException catch (e) {
      // انحذف من جهاز تاني = تمام
      if (e.kind != ApiErrorKind.notFound) rethrow;
    }
    final current = state.valueOrNull ?? const <ApiKeyInfo>[];
    for (final k in current) {
      if (k.id == id) _replace(k.copyWith(revokedAt: DateTime.now().toUtc()));
    }
  }

  void _replace(ApiKeyInfo item) {
    final current = [...?state.valueOrNull];
    final i = current.indexWhere((k) => k.id == item.id);
    if (i < 0) return;
    current[i] = item;
    state = AsyncData(current);
  }
}

final apiKeysProvider = AsyncNotifierProvider.autoDispose<ApiKeysNotifier, List<ApiKeyInfo>>(ApiKeysNotifier.new);

/// مفتاح من القائمة (عنوان شاشة الاستخدام)
final apiKeyByIdProvider = Provider.autoDispose.family<ApiKeyInfo?, String>((ref, id) {
  for (final k in ref.watch(apiKeysProvider).valueOrNull ?? const <ApiKeyInfo>[]) {
    if (k.id == id) return k;
  }
  return null;
});

/// النطاقات لنافذة الإنشاء (`GET /me/api-keys/scopes`)
final apiKeyScopesProvider = FutureProvider.autoDispose<List<ApiKeyScope>>((ref) async {
  ref.watch(cacheOwnerProvider);
  final repo = ref.watch(apiKeysRepositoryProvider);
  _requireOnline(ref);
  return repo.scopes();
});

/// الاستخدام (آخر 7 أيام)
final apiKeyUsageProvider = FutureProvider.autoDispose.family<List<ApiKeyUsageDay>, String>((ref, id) async {
  ref.watch(cacheOwnerProvider);
  final repo = ref.watch(apiKeysRepositoryProvider);
  _requireOnline(ref);
  return repo.usage(id);
});
