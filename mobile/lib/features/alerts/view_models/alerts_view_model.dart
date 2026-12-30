import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/user_cache_guard.dart';
import '../../../core/data/network_status.dart';

import '../../../core/data/app_lifecycle.dart';
import '../../../core/data/deferred_commits.dart';
import '../../../core/network/api_error_text.dart';
import '../../../core/network/api_exception.dart';
import '../../../l10n/app_localizations.dart';
import '../../markets/data/instrument_resolver.dart';
import '../../markets/models/market_models.dart';
import '../data/alerts_repository.dart';
import '../models/price_alert.dart';

/// H5b: التنبيهات على الخادم والجهاز بدون اتصال: الإنشاء والحذف والإيقاف
/// بيقولوا إنهن بدهن اتصال، وما في طابور مخفي.
final class AlertsOfflineException implements Exception {
  const AlertsOfflineException();
}

/// كل التنبيهات بدها اتصال؟ G1: التنبيهات على الخادم بس، فكل إنشاء / حذف /
/// إيقاف بدو اتصال (true). مكشوف كـ provider للاختبارات.
final alertsNeedConnectionProvider = Provider<bool>((ref) => true);

/// "Set alert" وتنبيهات الأداة بشاشة السوق: بس لما الأداة محلولة من الخادم
/// (G1: الذهب؛ لسّا مش معروفة = لأ).
final alertsAvailableProvider = Provider.family<bool, String>(
  (ref, symbol) => ref.watch(realSymbolsProvider).contains(symbol),
);

/// R6a: نص خطأ تنبيه (EN + AR) من المحلّل الموحّد: بدون اتصال (H5b)، الحد
/// (400 من `/me/price-alerts`: "At most N active price alerts")، بيانات مرفوضة
/// (422)، وغير هيك [apiErrorText] (429 مع الثواني، offline، ...)
String alertErrorText(AppLocalizations l10n, Object error, {required String fallback}) {
  if (error is AlertsOfflineException) return l10n.alertsOfflineAction;
  if (error is! ApiException) return fallback;
  if (error.statusCode == 400) return l10n.alertLimitReached;
  if (error.statusCode == 422) return l10n.alertRejected;
  if (error.kind == ApiErrorKind.notFound) return l10n.alertGone;
  if (error.kind == ApiErrorKind.server || error.kind == ApiErrorKind.unknown) return fallback;
  return apiErrorText(l10n, error);
}

/// ViewModel التنبيهات (مشترك: شاشة السوق تنشئ، والإشعارات بتعرض الكل).
///
/// - الإنشاء محمي من الضغط المزدوج (طلب واحد بنفس الوقت).
/// - الحذف والإيقاف متفائلين (الواجهة بتتحدّث فورًا)، وبيرجعوا لو فشل الطلب.
/// - كل الطلبات بالدور (طابور): فحص الأسعار بيستنّى أي تعديل جاري، فبيشتغل
///   على النسخة المحفوظة (التعديل بيربح)، والحذف بعد ما اشتغل بيرجّع (Undo)
///   حالته الحقيقية.
/// - أول تحميل بينهي يلي انتهت مدتهم والتطبيق مسكّر.
class AlertsViewModel extends AsyncNotifier<List<PriceAlert>> {
  bool _creating = false;
  Future<void> _queue = Future.value();

  /// R6a: حذف تنبيهات الخادم المأجّل (ما في restore)
  final DeferredCommits _pendingDeletes = DeferredCommits();

  /// حذف مأجّل لسّا ما انبعت؟ (الاختبارات)
  bool isRemovalPending(String id) => _pendingDeletes.isPending(id);


  AlertsRepository get _repo => ref.read(alertsRepositoryProvider);

  DateTime _now() => ref.read(alertsClockProvider)();

  @override
  Future<List<PriceAlert>> build() async {
    final repo = ref.watch(alertsRepositoryProvider);
    // H5d: حساب تاني / خروج: القائمة القديمة بتنمسح من الذاكرة قبل إعادة البناء
    ref.listen<String>(cacheOwnerProvider, (_, __) => state = const AsyncData([]));
    // R6a: التطبيق راح عالخلفية → الحذوفات المأجّلة بتنبعت هلق
    ref.listen<bool>(appActiveProvider, (_, active) {
      if (!active) commitPendingRemovals();
    });
    final list = await repo.list();
    // حذف لسّا مأجّل ما بيرجع يبيّن
    return [
      for (final a in list)
        if (!_pendingDeletes.isPending(a.id)) a,
    ];
  }

  bool get isCreating => _creating;

  /// R6d: `price_alert` عالـ WebSocket (الخادم شغّل [alertId]): القائمة من جديد
  /// مرة وحدة (Triggered + السعر من `/history`). مش محمّلة = ولا شي (بتنحمّل
  /// لاحقًا صح). الفشل بيخلّي القائمة متل ما هي.
  Future<void> refreshFired(String alertId) async {
    if (state.valueOrNull == null || state.isLoading) return;
    try {
      final list = await _serial(() => _repo.list());
      state = AsyncData([
        for (final a in list)
          if (!_pendingDeletes.isPending(a.id)) a,
      ]);
    } catch (_) {
      // الفتح / السحب الجاي
    }
  }

  /// [remote] = تنبيه خادم (أو إنشاء على أداة حقيقية)
  void _requireOnline({required bool remote}) {
    if ((remote || ref.read(alertsNeedConnectionProvider)) &&
        ref.read(networkStatusProvider) == NetworkStatus.offline) {
      throw const AlertsOfflineException();
    }
  }

  /// بيشغّل [op] بعد يلي قبلها
  Future<T> _serial<T>(Future<T> Function() op) {
    final run = _queue.then((_) => op());
    _queue = run.then<void>((_) {}, onError: (Object _) {});
    return run;
  }

  /// null = في طلب إنشاء جاري أصلًا (ضغطة مزدوجة). الخطأ بيوصل للمنادي.
  Future<PriceAlert?> create(AlertDraft draft) async {
    if (_creating) return null;
    _requireOnline(remote: true);
    _creating = true;
    try {
      final alert = await _serial(() => _repo.create(draft));
      final current = state.valueOrNull ?? const <PriceAlert>[];
      state = AsyncData([alert, ...current.where((a) => a.id != alert.id)]);
      return alert;
    } finally {
      _creating = false;
    }
  }

  /// "Set again" لتنبيه اشتغل: تنبيه Active جديد بنفس المستوى والاتجاه.
  /// [current] = السعر هلق (إذا أصلًا ورا المستوى بيستنّى عبور جديد).
  Future<PriceAlert?> setAgain(PriceAlert alert, {Quote? current}) {
    if (!alert.state.actions.contains(AlertAction.setAgain)) return Future.value();
    return create(AlertDraft.again(alert, now: _now(), current: current?.price));
  }

  /// بيرجّع التنبيه المحذوف بحالته المحفوظة (لزر Undo)، أو null إذا مش موجود
  Future<PriceAlert?> remove(String id) async {
    final current = state.valueOrNull ?? const <PriceAlert>[];
    final index = current.indexWhere((a) => a.id == id);
    if (index < 0) return null;
    _requireOnline(remote: current[index].remote);
    final removed = current[index];
    state = AsyncData([...current]..removeAt(index));
    final repo = _repo;
    if (!repo.restorable(id)) {
      // R6a: تنبيه خادم: الصف راح، الـ DELETE بيستنّى [commitRemove] (Undo بيلغيه)
      _pendingDeletes.add(id, () async {
        try {
          await _serial(() => repo.delete(id));
        } catch (_) {
          _insert(removed);
          rethrow;
        }
      });
      return removed;
    }
    try {
      return await _serial(() => repo.delete(id)) ?? removed;
    } catch (_) {
      _insert(removed, at: index);
      rethrow;
    }
  }

  /// R6a: الـ snackbar تسكّرت بدون Undo → الـ DELETE هلق (الفشل بيرجّع الصف)
  Future<void> commitRemove(String id) => _pendingDeletes.commit(id);

  /// R6a: الشاشة انسكّرت / التطبيق بالخلفية → كل حذف مأجّل بينبعت
  Future<void> commitPendingRemovals() => _pendingDeletes.commitAll();

  /// Undo. true = رجع متل ما كان؛ false = اشتغل أو انتهى، ما رجع شي (الشاشة
  /// بتقول "تعذّرت استعادة التنبيه كما كان"). فشل الطلب بيوصل للمنادي.
  Future<bool> undoRemove(PriceAlert alert) async {
    // لسّا ما انبعت → ما انحذف شي، الصف بيرجع بس
    if (_pendingDeletes.cancel(alert.id)) {
      _insert(alert);
      return true;
    }
    if (!alertRecreatable(alert, _now())) return false;
    _requireOnline(remote: alert.remote);
    try {
      final restored = await _serial(() => _repo.restore(alert));
      _insert(restored);
      return true;
    } on AlertNotRecreatable {
      return false;
    }
  }

  Future<void> setActive(String id, {required bool active}) async {
    final current = state.valueOrNull ?? const <PriceAlert>[];
    final index = current.indexWhere((a) => a.id == id);
    if (index < 0) return;
    _requireOnline(remote: current[index].remote);
    final before = current[index];
    final optimistic = before.moveTo(active ? AlertStatus.active : AlertStatus.paused);
    if (optimistic == null) return;
    state = AsyncData([...current]..[index] = optimistic);
    try {
      // الـ repository بيرجّع النسخة المحفوظة (إذا اشتغل قبل الإيقاف بيضل Triggered)
      final saved = await _serial(() => _repo.setActive(id, active: active));
      _replace(saved);
    } catch (_) {
      _replace(before);
      rethrow;
    }
  }

  void _insert(PriceAlert alert, {int? at}) {
    final current = [...?state.valueOrNull]..removeWhere((a) => a.id == alert.id);
    final position = (at ?? current.indexWhere((a) => a.createdAt.isBefore(alert.createdAt)))
        .clamp(-1, current.length);
    if (position < 0) {
      current.add(alert);
    } else {
      current.insert(position, alert);
    }
    state = AsyncData(current);
  }

  /// بس إذا لسّا بالقائمة (تنبيه انحذف ما بيرجع من فحص قديم)
  void _replace(PriceAlert alert) {
    final current = state.valueOrNull;
    if (current == null || !current.any((a) => a.id == alert.id)) return;
    state = AsyncData([for (final a in current) a.id == alert.id ? alert : a]);
  }
}

final alertsViewModelProvider =
    AsyncNotifierProvider<AlertsViewModel, List<PriceAlert>>(AlertsViewModel.new);

/// تنبيهات أداة وحدة (شاشة السوق)
final alertsForSymbolProvider = Provider.family<AsyncValue<List<PriceAlert>>, String>(
  (ref, symbol) => ref
      .watch(alertsViewModelProvider)
      .whenData((list) => [for (final a in list) if (a.symbol == symbol) a]),
);

/// عدد التنبيهات بقسم "Active" (نشطة + موقوفة) - تسمية قسم Alerts بالإشعارات
final activeAlertCountProvider = Provider<int>(
  (ref) => ref.watch(alertsViewModelProvider.select(
    (v) => v.valueOrNull?.where((a) => !a.status.isHistory).length ?? 0,
  )),
);
