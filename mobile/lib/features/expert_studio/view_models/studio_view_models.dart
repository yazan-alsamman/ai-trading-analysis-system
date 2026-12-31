import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/user_cache_guard.dart';
import '../../community/data/expert_studio_repository.dart';
import '../../community/data/experts_repository.dart';
import '../../community/models/expert_plan.dart';
import '../data/studio_repository.dart';
import '../models/studio_models.dart';

/// الملف التعريفي (null = ما انعمل لسّا: شاشة "إنشاء الملف التعريفي")
class StudioProfileViewModel extends AutoDisposeAsyncNotifier<ExpertOwnProfile?> {
  @override
  Future<ExpertOwnProfile?> build() => ref.watch(studioRepositoryProvider).profile();

  /// بيرمي الخطأ للشاشة (هي بتعرضه). نجح → الحالة الجديدة + لوحة الخبير بتتحدّث
  Future<ExpertOwnProfile> save(ExpertOwnProfile profile) async {
    final saved = await ref.read(studioRepositoryProvider).saveProfile(profile);
    state = AsyncData(saved);
    ref.invalidate(expertDetailProvider(ref.read(cacheOwnerProvider)));
    return saved;
  }
}

final studioProfileProvider =
    AsyncNotifierProvider.autoDispose<StudioProfileViewModel, ExpertOwnProfile?>(StudioProfileViewModel.new);

/// خطط الاشتراك (كلها، الموقوفة معها). كل تعديل → القائمة من الخادم من جديد
/// ولوحة الخبير كمان ([ownPlansProvider]).
class StudioPlansViewModel extends AutoDisposeAsyncNotifier<List<ExpertPlan>> {
  StudioRepository get _repo => ref.read(studioRepositoryProvider);

  @override
  Future<List<ExpertPlan>> build() => ref.watch(studioRepositoryProvider).plans();

  Future<void> _reload() async {
    ref.invalidate(ownPlansProvider);
    try {
      state = AsyncData(await _repo.plans());
    } on Object {
      // الحفظ نجح؛ القائمة بتنقرا بالسحب
    }
  }

  Future<ExpertPlan> create(PlanDraft draft) async {
    final plan = await _repo.createPlan(draft);
    await _reload();
    return plan;
  }

  Future<ExpertPlan?> edit(ExpertPlan plan, PlanDraft draft) async {
    final changes = draft.patchBody(plan);
    if (changes.isEmpty) return plan;
    final saved = await _repo.updatePlan(plan.id, changes);
    await _reload();
    return saved;
  }

  /// "إيقاف الخطة" (`DELETE`: الخطط ما بتنحذف)
  Future<void> deactivate(ExpertPlan plan) async {
    await _repo.deactivatePlan(plan.id);
    await _reload();
  }

  Future<void> refresh() async {
    ref.invalidateSelf();
    await future.then<void>((_) {}, onError: (Object _) {});
  }
}

final studioPlansProvider =
    AsyncNotifierProvider.autoDispose<StudioPlansViewModel, List<ExpertPlan>>(StudioPlansViewModel.new);

/// عدد الخطط المفعّلة (الحد [kMaxActivePlans])
int activePlanCount(List<ExpertPlan> plans) => plans.where((p) => p.isActive).length;

/// الأرباح (ملخّص، مدفوعات تجريبية)
final studioEarningsProvider = FutureProvider.autoDispose<ExpertEarnings>((ref) => ref.watch(studioRepositoryProvider).earnings());
