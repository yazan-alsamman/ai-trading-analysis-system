import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/app_lifecycle.dart';
import '../../../core/data/deferred_commits.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../core/network/api_exception.dart';
import '../../../models/user_model.dart';
import '../../auth/auth_state.dart';
import '../data/custom_strategies_repository.dart';
import '../models/custom_strategy_models.dart';
import 'strategy_lab_providers.dart';

// ═══════════════════════════════════════════════════════════
// R7d: استراتيجيات المستخدم. نفس قاعدة R7c3: بلا اتصال = ولا طلب، القائمة يلي
// انحمّلت بتضل، والإنشاء / التعديل / الحذف / التشغيل معطّلين؛ رجوع الاتصال /
// التطبيق (epoch بعد المهلة) = طلب واحد. الحذف = DeferredCommits (الـ DELETE
// بيستنّى إغلاق الـ snackbar، Undo بيلغيه، ولا مرة منعيد الإنشاء).
// ═══════════════════════════════════════════════════════════

/// "بلا اتصال" بلا طلب (نفس نوع خطأ الشبكة)
const ApiException kCustomOffline = ApiException(ApiErrorKind.network);

bool _online(Ref ref) => ref.read(labConnectionProvider).online;

/// قائمة استراتيجياتي (الأقدم أولًا متل الخادم)؛ الحذف المأجّل ما بيبيّن
class MyStrategiesNotifier extends AsyncNotifier<List<CustomStrategySummary>> {
  final DeferredCommits _pendingDeletes = DeferredCommits();

  /// حذف لسّا ما انبعت (الاختبارات)
  bool isRemovalPending(String id) => _pendingDeletes.isPending(id);

  CustomStrategiesRepository get _repo => ref.read(customStrategiesRepositoryProvider);

  List<CustomStrategySummary> _visible(Iterable<CustomStrategySummary> items) => [
        for (final s in items)
          if (!_pendingDeletes.isPending(s.id)) s,
      ];

  @override
  Future<List<CustomStrategySummary>> build() async {
    ref.watch(cacheOwnerProvider);
    // رجوع الاتصال / التطبيق = سؤال واحد (القائمة بتضل إذا فشل)
    ref.listen<int>(labConnectionProvider.select((c) => c.epoch), (_, __) => _refreshQuietly());
    // التطبيق بالخلفية = الحذوفات المأجّلة بتنبعت هلق
    ref.listen<bool>(appActiveProvider, (_, active) {
      if (!active) commitPendingRemovals();
    });
    if (!_online(ref)) throw kCustomOffline;
    final page = await ref.watch(customStrategiesRepositoryProvider).list();
    return _visible(page.items);
  }

  Future<void> _refreshQuietly() async {
    if (!_online(ref)) return;
    if (!state.hasValue) {
      ref.invalidateSelf();
      return;
    }
    try {
      final page = await _repo.list();
      state = AsyncData(_visible(page.items));
    } on Object {
      // آخر قائمة بتضل
    }
  }

  /// سحب للتحديث (بلا اتصال = ولا شي)
  Future<void> refresh() async {
    if (!_online(ref)) return;
    if (!state.hasValue) {
      ref.invalidateSelf();
      return;
    }
    final page = await _repo.list();
    state = AsyncData(_visible(page.items));
  }

  void _requireOnline() {
    if (!_online(ref)) throw kCustomOffline;
  }

  /// بعد حفظ / نسخ: بيستبدل أو بيضيف (الترتيب: تاريخ الإنشاء)
  void upsert(CustomStrategySummary item) {
    final current = [...?state.valueOrNull];
    final index = current.indexWhere((s) => s.id == item.id);
    if (index >= 0) {
      current[index] = item;
    } else {
      current.add(item);
    }
    state = AsyncData(current);
  }

  /// إعادة تسمية (`PATCH`)؛ الخطأ بيوصل للمنادي
  Future<CustomStrategySummary> rename(String id, String name) async {
    _requireOnline();
    final saved = await _repo.rename(id, name.trim());
    upsert(saved.summary);
    return saved.summary;
  }

  /// نسخة (`POST …/clone`)؛ 400 = الحد (بيتحدّث الرقم)
  Future<CustomStrategySummary> duplicate(String id) async {
    _requireOnline();
    await commitPendingRemovals();
    try {
      final copy = await _repo.duplicate(id);
      upsert(copy.summary);
      return copy.summary;
    } catch (error) {
      noteLimitError(ref, error);
      rethrow;
    }
  }

  /// Prompt 15: نسخ استراتيجية عامة (`POST /custom-strategies/public/{id}/clone`)؛
  /// 400 = الحد (بيتحدّث الرقم)
  Future<CustomStrategySummary> clonePublic(String publicId) async {
    _requireOnline();
    await commitPendingRemovals();
    try {
      final copy = await _repo.clonePublic(publicId);
      // القائمة ما انحمّلت بعد = سؤال جديد (ولا قائمة فيها النسخة بس)
      state.hasValue ? upsert(copy.summary) : ref.invalidateSelf();
      return copy.summary;
    } catch (error) {
      noteLimitError(ref, error);
      rethrow;
    }
  }

  /// الصف بيختفي هلق؛ الـ DELETE بيستنّى [commitRemove] (Undo = [undoRemove]).
  /// null = مش موجود.
  CustomStrategySummary? remove(String id) {
    final current = state.valueOrNull ?? const <CustomStrategySummary>[];
    final index = current.indexWhere((s) => s.id == id);
    if (index < 0) return null;
    _requireOnline();
    final removed = current[index];
    state = AsyncData([...current]..removeAt(index));
    final repo = _repo;
    _pendingDeletes.add(id, () async {
      try {
        await repo.delete(id);
      } on ApiException catch (e) {
        // انحذفت أصلًا (جهاز تاني) = تمام
        if (e.kind == ApiErrorKind.notFound) return;
        _insert(removed, at: index);
        rethrow;
      } catch (_) {
        _insert(removed, at: index);
        rethrow;
      }
    });
    return removed;
  }

  /// الـ snackbar تسكّرت بلا Undo → الـ DELETE هلق (الفشل بيرجّع الصف)
  Future<void> commitRemove(String id) => _pendingDeletes.commit(id);

  /// خلفية / إنشاء جديد (الخادم لسّا بيعدّها) → كل حذف مأجّل هلق
  Future<void> commitPendingRemovals() => _pendingDeletes.commitAll();

  /// Undo: لسّا ما انبعت = بيرجع الصف بس (ولا طلب)
  void undoRemove(CustomStrategySummary item) {
    if (_pendingDeletes.cancel(item.id)) _insert(item);
  }

  void _insert(CustomStrategySummary item, {int? at}) {
    final current = [...?state.valueOrNull];
    if (current.any((s) => s.id == item.id)) return;
    if (at != null && at <= current.length) {
      current.insert(at, item);
    } else {
      final created = item.createdAt;
      final i = created == null ? -1 : current.indexWhere((s) => s.createdAt != null && s.createdAt!.isAfter(created));
      current.insert(i < 0 ? current.length : i, item);
    }
    state = AsyncData(current);
  }
}

final myStrategiesProvider =
    AsyncNotifierProvider<MyStrategiesNotifier, List<CustomStrategySummary>>(MyStrategiesNotifier.new);

/// استراتيجية من القائمة بمفتاحها (`custom:<uuid>`) - null = مش موجودة / ما انحمّلت
final myStrategyByKeyProvider = Provider.family<CustomStrategySummary?, String>((ref, key) {
  for (final s in ref.watch(myStrategiesProvider).valueOrNull ?? const <CustomStrategySummary>[]) {
    if (s.key == key) return s;
  }
  return null;
});

/// تفاصيل (التعريف) لكل (id، نسخة): تعديل = نسخة جديدة = سؤال جديد. فشل / بلا
/// اتصال = بيرجع يسأل مرة عند رجوع الاتصال.
typedef CustomDetailKey = ({String id, int version});

final customStrategyDetailProvider = FutureProvider.family<CustomStrategyDetail, CustomDetailKey>((ref, key) async {
  ref.watch(cacheOwnerProvider);
  try {
    if (!_online(ref)) throw kCustomOffline;
    return await ref.watch(customStrategiesRepositoryProvider).get(key.id);
  } catch (_) {
    ref.listen<int>(labConnectionProvider.select((c) => c.epoch), (_, __) => ref.invalidateSelf());
    rethrow;
  }
});

/// كتالوج الباني (`GET /custom-strategies/schema`) للجلسة؛ فشل = سؤال عند رجوع الاتصال
final builderCatalogProvider = FutureProvider<BuilderCatalog>((ref) async {
  try {
    if (!_online(ref)) throw kCustomOffline;
    return await ref.watch(customStrategiesRepositoryProvider).schema();
  } catch (_) {
    ref.listen<int>(labConnectionProvider.select((c) => c.epoch), (_, __) => ref.invalidateSelf());
    rethrow;
  }
});

// ── الحد ─────────────────────────────────────────────────────

/// حد الخادم لكل دور (`CUSTOM_STRATEGY_LIMIT_<ROLE>`، VERIFY: ما في route بيقولو)
int customStrategyLimitForRole(UserRole? role) => switch (role) {
      UserRole.analyst || UserRole.expert || UserRole.admin => 50,
      _ => 5,
    };

/// رقم الحد من رسالة 400 ("At most N …") بيغلب جدول الأدوار (لكل حساب)
final customStrategyLimitOverrideProvider = StateProvider<int?>((ref) {
  ref.watch(cacheOwnerProvider);
  return null;
});

final customStrategyLimitProvider = Provider<int>(
  (ref) => ref.watch(customStrategyLimitOverrideProvider) ?? customStrategyLimitForRole(ref.watch(currentUserRoleProvider)),
);

/// 400 "At most N custom strategies" = الحد الحقيقي N
void noteLimitError(Ref ref, Object error) {
  if (customLimitFrom(error) case final limit?) ref.read(customStrategyLimitOverrideProvider.notifier).state = limit;
}
