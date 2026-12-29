import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/network_status.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../markets/models/market_models.dart';
import '../data/strategy_signals_repository.dart';
import '../models/strategy_signals_failure.dart';
import '../models/strategy_signals_models.dart';

// ═══════════════════════════════════════════════════════════
// MOBILE-07: "استراتيجياتي المفعّلة" - قائمة وحدة للمختبر وللشاشة (لكل حساب)
// ═══════════════════════════════════════════════════════════
//
// - بلا اتصال = ولا طلب (فشل offline فورًا).
// - الإيقاف / الإشعارات: تفاؤلي (بيتغيّر فورًا) وبيرجع إذا فشل.
// - الحذف: DELETE فورًا؛ "تراجع" = POST بنفس الحقول (تفعيل جديد بمعرّف جديد).
// - طلب واحد لكل تفعيل بنفس الوقت (ضغطة تانية بتنتجاهل).

class StrategyActivationsViewModel extends AsyncNotifier<List<StrategyActivation>> {
  final Set<String> _busy = {};

  StrategySignalsRepository get _repo => ref.read(strategySignalsRepositoryProvider);

  @override
  Future<List<StrategyActivation>> build() async {
    ref.watch(cacheOwnerProvider);
    _busy.clear();
    try {
      return await ref.watch(strategySignalsRepositoryProvider).activations();
    } catch (error) {
      throw strategySignalsFailureFrom(error);
    }
  }

  void _ensureOnline() {
    if (ref.read(networkStatusProvider) == NetworkStatus.offline) {
      throw const StrategySignalsFailure(StrategySignalsFailureKind.offline);
    }
  }

  List<StrategyActivation> get _list => state.valueOrNull ?? const [];

  void _replace(StrategyActivation updated) =>
      state = AsyncData([for (final a in _list) if (a.id == updated.id) updated else a]);

  /// السحب للتحديث / "حاول مجددًا". فشل مع قائمة ظاهرة = بترجع للمتصل (snackbar).
  Future<void> refresh() async {
    if (!state.hasValue) {
      ref.invalidateSelf();
      await future.then((_) {}, onError: (Object _) {});
      return;
    }
    try {
      state = AsyncData(await _repo.activations());
    } catch (error) {
      throw strategySignalsFailureFrom(error);
    }
  }

  /// تفعيل جديد (201) - بينضاف لآخر القائمة
  Future<StrategyActivation> activate(ActivationDraft draft) async {
    _ensureOnline();
    try {
      final created = await _repo.activate(draft);
      state = AsyncData([..._list.where((a) => a.id != created.id), created]);
      return created;
    } catch (error) {
      throw strategySignalsFailureFrom(error);
    }
  }

  /// [run] بيبعت الطلب؛ [optimistic] الحالة يلي بتنعرض لحد ما يرجع الجواب.
  /// null = طلب تاني ماشي لنفس التفعيل.
  Future<StrategyActivation?> _patch(String id, StrategyActivation Function(StrategyActivation) optimistic,
      Future<StrategyActivation> Function() run) async {
    final before = _list.where((a) => a.id == id).firstOrNull;
    if (before == null || _busy.contains(id)) return null;
    _ensureOnline();
    _busy.add(id);
    _replace(optimistic(before));
    try {
      final saved = await run();
      _replace(saved);
      return saved;
    } catch (error) {
      final failure = strategySignalsFailureFrom(error);
      if (failure.kind == StrategySignalsFailureKind.notFound) {
        state = AsyncData([for (final a in _list) if (a.id != id) a]);
      } else {
        _replace(before);
      }
      throw failure;
    } finally {
      _busy.remove(id);
    }
  }

  /// إيقاف مؤقّت (`is_active = false`) أو تشغيل
  Future<StrategyActivation?> setActive(String id, bool active) =>
      _patch(id, (a) => a.copyWith(isActive: active), () => _repo.update(id, isActive: active));

  Future<StrategyActivation?> setNotify(String id, bool notify) =>
      _patch(id, (a) => a.copyWith(notify: notify), () => _repo.update(id, notify: notify));

  /// اسم فاضي = يمسح الاسم (بيرجع اسم الاستراتيجية)
  Future<StrategyActivation?> rename(String id, String name) => _patch(
        id,
        (a) => name.trim().isEmpty ? a.copyWith(clearName: true) : a.copyWith(name: name.trim()),
        () => _repo.update(id, name: name),
      );

  /// الحذف: بيرجع التفعيل يلي انشال (لـ "تراجع")؛ null = طلب تاني ماشي / مش موجود.
  /// 404 = أصلًا انحذف (النتيجة نفسها).
  Future<StrategyActivation?> remove(String id) async {
    final target = _list.where((a) => a.id == id).firstOrNull;
    if (target == null || _busy.contains(id)) return null;
    _ensureOnline();
    _busy.add(id);
    try {
      await _repo.deactivateForever(id);
    } catch (error) {
      final failure = strategySignalsFailureFrom(error);
      if (failure.kind != StrategySignalsFailureKind.notFound) throw failure;
    } finally {
      _busy.remove(id);
    }
    state = AsyncData([for (final a in _list) if (a.id != id) a]);
    return target;
  }

  /// "تراجع" بعد الحذف: نفس التفعيل من جديد (POST)
  Future<StrategyActivation> restore(StrategyActivation removed) => activate(ActivationDraft.restoring(removed));
}

final strategyActivationsProvider =
    AsyncNotifierProvider<StrategyActivationsViewModel, List<StrategyActivation>>(StrategyActivationsViewModel.new);

/// مفتاح الإعداد المعروض بالمختبر (الاستراتيجية + الأداة + الإطار + الإعدادات)
typedef ActivationQuery = ({String strategyKey, String instrumentId, Timeframe timeframe, Map<String, num> params});

/// تفعيل الإعداد المعروض (null = مش مفعّل، أو القائمة لسّا ما انحمّلت)
StrategyActivation? activationFor(List<StrategyActivation> list, ActivationQuery q) => list
    .where((a) => a.matches(strategyKey: q.strategyKey, instrumentId: q.instrumentId, timeframe: q.timeframe, requestParams: q.params))
    .firstOrNull;
