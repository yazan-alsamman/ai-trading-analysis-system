import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../app/shell/shell_tab.dart';
import '../../../core/data/app_lifecycle.dart';
import '../../../core/data/deferred_commits.dart';
import '../../../core/data/low_data_mode.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/cache_support.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../../providers/locale_provider.dart';
import '../data/caching_notifications_repository.dart';
import '../data/notification_preferences_repository.dart';
import '../data/notifications_repository.dart';
import '../models/app_notification.dart';
import '../models/notification_preferences.dart' as prefs;

/// ViewModel مركز الإشعارات (مشترك: الجرس بالـ Home بيقرأ عدد غير المقروء).
///
/// - تبديل اللغة بيعيد التحميل (النص من الخادم بلغة الحساب).
/// - مقروء / حذف متفائلين (الواجهة فورًا) وبيرجعوا لو فشل الطلب.
/// - سحب للتحديث مرتين ورا بعض: نتيجة الطلب الأقدم بتنرمى (عدّاد أجيال).
/// - H4b: تنبيهات السعر والفرص بتتبع التفضيلات (قناة "داخل التطبيق" + النوع)؛
///   المطفي ما بيظهر بالقائمة ولا بالجرس - **بالمحاكاة بس**: الخادم بيعبّي
///   الصندوق دايمًا (R6a).
/// - R6a (الخادم): صفحات ([loadMore])، عدد غير المقروء من `/unread-count`
///   ([serverUnread]) بدون polling (فتح التطبيق، فتح الشاشة، السحب)، والحذف
///   مأجّل ([commitRemove] / [undoRemove] / [commitPendingRemovals]) لأنو ما في
///   route للاسترجاع. التطبيق راح عالخلفية → كل حذف مأجّل بينبعت.
class NotificationsViewModel extends AsyncNotifier<List<AppNotification>> {
  var _generation = 0;

  NotificationsRepository get _repo => ref.read(notificationsRepositoryProvider);

  String get _language => ref.read(localeProvider).languageCode;

  final DeferredCommits _pendingDeletes = DeferredCommits();

  /// عدد غير المقروء من الخادم (null = من القائمة المحمّلة)
  int? get serverUnread => _serverUnread;
  int? _serverUnread;

  /// في صفحة بعد يلي محمّلين؟
  bool get hasMore => _hasMore;
  bool _hasMore = false;

  /// عم تنحمّل الصفحة الجاية
  bool get loadingMore => _loadingMore;
  bool _loadingMore = false;
  int _nextOffset = 0;

  /// حذوفات انبعتت بعد أول صفحة (الـ offset بالخادم انزاح)
  int _committedDeletes = 0;

  /// حذف مأجّل لسّا ما انبعت؟ (الاختبارات)
  bool isRemovalPending(String id) => _pendingDeletes.isPending(id);

  @override
  Future<List<AppNotification>> build() async {
    final language = ref.watch(localeProvider.select((l) => l.languageCode));
    ref.watch(_inAppKindsProvider);
    final repo = ref.watch(notificationsRepositoryProvider);
    // H5c: حساب تاني (أو خروج): الصندوق والعدّاد القديمين بينمسحوا من الذاكرة
    // قبل إعادة البناء (Riverpod بيحمل القيمة السابقة لقدّام، حتى offline)
    ref.watch(cacheOwnerProvider);
    ref.listen<String>(cacheOwnerProvider, (_, __) {
      _serverUnread = null;
      _hasMore = false;
      state = const AsyncData([]);
    });
    // R6a: التطبيق راح عالخلفية → الحذوفات المأجّلة بتنبعت هلق
    ref.listen<bool>(appActiveProvider, (_, active) {
      if (!active) commitPendingRemovals();
    });
    // H5b: رجع الاتصال وإحنا على نسخة محفوظة أو حالة الـ offline → تحميل من
    // جديد (الجرس بالـ Home: بالـ Low data mode بيستنّى لحد ما الـ Home يبيّن)
    reloadWhenBackOnline(
      ref,
      tab: ShellTab.home,
      needed: () =>
          state.error is NoSavedDataException ||
          (repo is CachingNotificationsRepository &&
              repo.savedAt[CachingNotificationsRepository.inboxKey(language)] != null),
      reload: ref.invalidateSelf,
    );
    _generation++;
    final (first, unread) = await _firstPage(repo, language);
    _apply(first, unread);
    return _delivered(first.items);
  }

  /// أول صفحة + عدد غير المقروء (فشل العدّاد ما بيوقف القائمة)
  Future<(NotificationsPage, int?)> _firstPage(NotificationsRepository repo, String language) async {
    // بدون اتصال ما في طلب عدّاد (القائمة المحفوظة بتعدّ)
    final unread = ref.read(networkStatusProvider) == NetworkStatus.offline
        ? Future<int?>.value()
        : repo.unreadCount().then<int?>((n) => n, onError: (Object _) => null);
    final first = await repo.page(languageCode: language, offset: 0);
    // من الكاش (بدون اتصال) = العدّاد كمان قديم: من القائمة
    final fromCache = repo is CachingNotificationsRepository &&
        repo.savedAt[CachingNotificationsRepository.inboxKey(language)] != null;
    return (first, fromCache ? null : await unread);
  }

  void _apply(NotificationsPage first, int? unread) {
    _serverUnread = unread;
    _hasMore = first.hasMore;
    _nextOffset = first.nextOffset;
    _committedDeletes = 0;
  }

  /// بدون اتصال (H5b، فوق الكاش) ما في شي يتحدّث: الشاشة بتقول ليش.
  /// R6a: فتح الشاشة والسحب = هالطلب (القائمة + العدّاد)
  Future<void> refresh() async {
    if (_repo is CachingNotificationsRepository && ref.read(networkStatusProvider) == NetworkStatus.offline) {
      throw const NoSavedDataException();
    }
    final generation = ++_generation;
    final (first, unread) = await _firstPage(_repo, _language);
    if (generation != _generation) return;
    _apply(first, unread);
    // حذف لسّا مأجّل ما بيرجع يبيّن مع القائمة الجديدة
    state = AsyncData(_delivered([
      for (final n in first.items)
        if (!_pendingDeletes.isPending(n.id)) n,
    ]));
  }

  /// R6a: الصفحة الجاية (زر "Show more"). مكرّر (انزاح بالخادم) بينرمى.
  Future<void> loadMore() async {
    final current = state.valueOrNull;
    if (current == null || !_hasMore || _loadingMore) return;
    _loadingMore = true;
    final generation = _generation;
    _notify();
    try {
      final offset = (_nextOffset - _committedDeletes).clamp(0, _nextOffset);
      final next = await _repo.page(languageCode: _language, offset: offset);
      if (generation != _generation) return;
      _hasMore = next.hasMore && next.items.isNotEmpty;
      _nextOffset = next.nextOffset + _committedDeletes;
      final seen = {for (final n in state.valueOrNull ?? current) n.id};
      state = AsyncData([
        ...?state.valueOrNull,
        ..._delivered([
          for (final n in next.items)
            if (!seen.contains(n.id) && !_pendingDeletes.isPending(n.id)) n,
        ]),
      ]);
    } finally {
      _loadingMore = false;
      if (generation == _generation) _notify();
    }
  }

  /// نفس القائمة بنسخة جديدة: يلي بيراقبوا (الجرس، "Show more") بيتحدّثوا
  void _notify() {
    final current = state.valueOrNull;
    if (current != null) state = AsyncData([...current]);
  }

  List<AppNotification> _delivered(List<AppNotification> list) {
    // R6a: الخادم بيعبّي الصندوق دايمًا، ما في فلتر "داخل التطبيق" (H4b TODO(API))
    if (ref.read(notificationsRealProvider)) return list;
    final allowed = ref.read(_inAppKindsProvider);
    return [
      for (final n in list)
        if (switch (n.kind) {
          NotificationKind.priceAlert => allowed.priceAlert,
          NotificationKind.opportunity => allowed.opportunity,
          NotificationKind.system => true,
        })
          n,
    ];
  }

  void _adjustUnread(int delta) {
    final count = _serverUnread;
    if (count != null) _serverUnread = (count + delta).clamp(0, 1 << 31);
  }

  Future<void> setRead(String id, {required bool read}) async {
    final before = _find(id);
    if (before == null || before.isRead == read) return;
    // الخادم ما عندو "غير مقروء" (السحب بيعلّم مقروء بس)
    if (!read && !_repo.supportsRestore) return;
    _adjustUnread(read ? -1 : 1);
    _replace(before.withRead(read));
    try {
      await _repo.setRead(id, read: read);
    } catch (_) {
      _adjustUnread(read ? 1 : -1);
      _replace(before);
      rethrow;
    }
  }

  Future<void> markAllRead() async {
    final before = state.valueOrNull;
    final unreadBefore = _serverUnread;
    if (before == null || (before.every((n) => n.isRead) && (unreadBefore ?? 0) == 0)) return;
    _serverUnread = unreadBefore == null ? null : 0;
    state = AsyncData([for (final n in before) n.withRead(true)]);
    try {
      await _repo.markAllRead();
    } catch (_) {
      _serverUnread = unreadBefore;
      state = AsyncData(before);
      rethrow;
    }
  }

  /// بيرجّع الإشعار المحذوف (لزر Undo). المحاكاة: الحذف هلق ([restore] بيرجّعه).
  /// الخادم (R6a): الصف بيختفي هلق والـ DELETE بيستنّى [commitRemove].
  Future<AppNotification?> remove(String id) async {
    final current = state.valueOrNull ?? const <AppNotification>[];
    final index = current.indexWhere((n) => n.id == id);
    if (index < 0) return null;
    final removed = current[index];
    if (!removed.isRead) _adjustUnread(-1);
    state = AsyncData([...current]..removeAt(index));
    final repo = _repo;
    if (!repo.supportsRestore) {
      _pendingDeletes.add(id, () async {
        try {
          await repo.delete(id);
          _committedDeletes++;
        } catch (_) {
          // ما انحذف: بيرجع مكانه
          if (!removed.isRead) _adjustUnread(1);
          _insert(removed);
          rethrow;
        }
      });
      return removed;
    }
    try {
      await repo.delete(id);
      return removed;
    } catch (_) {
      if (!removed.isRead) _adjustUnread(1);
      _insert(removed);
      rethrow;
    }
  }

  /// R6a: الـ snackbar تسكّرت بدون Undo → الـ DELETE هلق. الفشل بيرجّع الصف
  /// وبيوصل للمنادي (رسالة).
  Future<void> commitRemove(String id) => _pendingDeletes.commit(id);

  /// R6a: الشاشة انسكّرت / التطبيق بالخلفية → كل حذف مأجّل بينبعت هلق
  Future<void> commitPendingRemovals() => _pendingDeletes.commitAll();

  Future<void> undoRemove(AppNotification notification) async {
    if (_pendingDeletes.cancel(notification.id)) {
      // ما انبعت شي: الصف بيرجع بس
      if (!notification.isRead) _adjustUnread(1);
      _insert(notification);
      return;
    }
    // انبعت (أو الخادم): ما في استرجاع، وما منعيد إنشاء إشعار عملو الخادم
    if (!_repo.supportsRestore) return;
    await _repo.restore(notification.id);
    if (!notification.isRead) _adjustUnread(1);
    _insert(notification);
  }

  AppNotification? _find(String id) {
    for (final n in state.valueOrNull ?? const <AppNotification>[]) {
      if (n.id == id) return n;
    }
    return null;
  }

  void _replace(AppNotification notification) {
    final current = state.valueOrNull;
    if (current == null) return;
    state = AsyncData([for (final n in current) n.id == notification.id ? notification : n]);
  }

  /// بيرجع لمكانه حسب الوقت (الأحدث فوق)
  void _insert(AppNotification notification) {
    final current = [...?state.valueOrNull]..removeWhere((n) => n.id == notification.id);
    final at = current.indexWhere((n) => n.createdAt.isBefore(notification.createdAt));
    current.insert(at < 0 ? current.length : at, notification);
    state = AsyncData(current);
  }
}

/// أنواع بتوصل داخل التطبيق (H4b) - تغيير غيرها ما بيعيد التحميل
final _inAppKindsProvider = Provider<({bool priceAlert, bool opportunity})>((ref) {
  final p = ref.watch(notificationPreferencesProvider);
  return (
    priceAlert: p.deliversInApp(prefs.NotificationKind.priceAlert),
    opportunity: p.deliversInApp(prefs.NotificationKind.opportunity),
  );
});

final notificationsViewModelProvider =
    AsyncNotifierProvider<NotificationsViewModel, List<AppNotification>>(NotificationsViewModel.new);

/// عدد غير المقروء (شارة الجرس) - 0 لحد ما توصل القائمة. R6a: الخادم
/// (`/unread-count`، بيتعدّل مع كل مقروء / حذف) إذا موجود، وإلا من القائمة.
final unreadNotificationsProvider = Provider<int>((ref) {
  final list = ref.watch(notificationsViewModelProvider).valueOrNull;
  if (list == null) return 0;
  final server = ref.read(notificationsViewModelProvider.notifier).serverUnread;
  return server ?? list.where((n) => !n.isRead).length;
});
