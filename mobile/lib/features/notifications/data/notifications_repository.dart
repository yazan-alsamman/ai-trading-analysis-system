import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/data/json.dart';
import '../models/app_notification.dart';
import '../../../core/data/network_status.dart';
import '../../../core/database/cache_support.dart';
import '../../../core/database/database_providers.dart';
import '../../../core/database/user_cache_guard.dart';
import '../../markets/data/market_providers.dart';
import 'api_notifications_repository.dart';
import 'caching_notifications_repository.dart';
import '../../../core/network/api_providers.dart';

/// `NotificationRead` (docs/api/openapi.json) → domain. عنصر ناقص (id، نوع،
/// عنوان، وقت) بينرمى؛ نوع ما منعرفه بيضل (System) بعنوان الخادم ونصّه كما هم
/// (ممكن عربي: الخادم بيكتبهم بلغة تفضيلات الحساب، وما في باراميتر لغة).
final class NotificationDto {
  const NotificationDto(this.json);

  final Json json;

  AppNotification? toDomain() {
    final id = json.string('id')?.trim();
    final type = json.string('type')?.trim();
    final kind = NotificationKind.fromApi(type);
    final title = json.string('title')?.trim();
    final createdAt = json.dateTime('created_at');
    if (id == null || id.isEmpty || kind == null || title == null || title.isEmpty || createdAt == null) return null;
    final data = json.object('data');
    final symbol = _symbol(data);
    final conversation = data?.string('conversation_id')?.trim();
    final setup = data?.string('setup_id')?.trim();
    final signal = (data?.object('signal')?.string('id') ?? data?.string('signal_id'))?.trim();
    final position = data?.string('position_id')?.trim();
    final order = data?.string('order_id')?.trim();
    return AppNotification(
      id: id,
      kind: kind,
      title: title,
      body: json.string('body')?.trim() ?? '',
      createdAt: createdAt,
      symbol: symbol,
      readAt: json.dateTime('read_at'),
      type: type,
      conversationId: conversation == null || conversation.isEmpty ? null : conversation,
      setupId: setup == null || setup.isEmpty ? null : setup,
      signalId: signal == null || signal.isEmpty ? null : signal,
      positionId: position == null || position.isEmpty ? null : position,
      orderId: order == null || order.isEmpty ? null : order,
    );
  }

  /// الأداة المذكورة: `data.instrument.symbol` (price_alert، ai_setup، signal)،
  /// `data.instrument_symbol` (new_post)، أو `data.symbol` (المحاكاة والكاش).
  /// الضغط بيفتحها بس إذا بالكتالوج (الشاشة بتفحص).
  static String? _symbol(Json? data) {
    if (data == null) return null;
    final raw = data.object('instrument')?.string('symbol') ?? data.string('instrument_symbol') ?? data.string('symbol');
    final symbol = raw?.trim().toUpperCase();
    return symbol == null || symbol.isEmpty ? null : symbol;
  }
}

/// صفحة من صندوق الإشعارات (R6a). [nextOffset] = الـ offset للصفحة الجاية
/// (عدد العناصر يلي رجعت من الخادم، حتى يلي انرمت).
@immutable
final class NotificationsPage {
  const NotificationsPage({required this.items, required this.hasMore, required this.nextOffset});

  final List<AppNotification> items;
  final bool hasMore;
  final int nextOffset;
}

/// مصدر الإشعارات: الخادم (`/me/notifications`، [ApiNotificationsRepository]).
/// R6d: حقيقي دايمًا. ما في restore (الحذف مأجّل لحد ما تتسكّر الـ snackbar،
/// DeferredCommits) ولا "غير مقروء"، والتطبيق ما بيكتب بالصندوق أبدًا (تنبيه
/// محاكى اشتغل = ولا صف).
abstract interface class NotificationsRepository {
  /// أول صفحة (الأحدث أول). [languageCode] = مفتاح الكاش بس: نص الخادم بلغة
  /// تفضيلات الحساب (`language`).
  Future<List<AppNotification>> list({required String languageCode});

  /// R6a: صفحة من [offset]
  Future<NotificationsPage> page({required String languageCode, required int offset});

  /// R6a: عدد غير المقروء من الخادم (`GET /me/notifications/unread-count`)؛
  /// null = ما في: الجرس بيعدّ من القائمة
  Future<int?> unreadCount();

  Future<void> setRead(String id, {required bool read});
  Future<void> markAllRead();
  Future<void> delete(String id);
}

/// مصدر الإشعارات نفسه: الخادم دايمًا ([ApiNotificationsRepository]). R6d (D0 2):
/// متل الأخبار والمنشورات والخبراء، `notifications` بـ USE_REAL_API ما عاد بينقرا.
final notificationsSourceRepositoryProvider = Provider<NotificationsRepository>((ref) {
  ref.watch(cacheOwnerProvider);
  return ApiNotificationsRepository(ref.watch(apiClientProvider));
});

/// H5b: كاش الإشعارات (نفس قاعدة Drift)
final notificationsCacheProvider =
    Provider<NotificationsCache>((ref) => NotificationsCache(ref.watch(appDatabaseProvider)));

/// يلي بتقرأه الشاشات: المصدر، وفوقه طبقة الكاش (H5b، نفس مفتاح
/// `kMarketOfflineCache`). خاص بالحساب الداخل.
final notificationsRepositoryProvider = Provider<NotificationsRepository>(createNotificationsRepository);

/// منطق [notificationsRepositoryProvider] (الاختبارات بترجّعه)
NotificationsRepository createNotificationsRepository(Ref ref) {
  final source = ref.watch(notificationsSourceRepositoryProvider);
  if (!ref.watch(marketCacheEnabledProvider)) return source;
  final caching = CachingNotificationsRepository(
    source: source,
    cache: ref.watch(notificationsCacheProvider),
    isOffline: () => ref.read(networkStatusProvider) == NetworkStatus.offline,
    owner: ref.watch(cacheOwnerProvider),
    sourceKey: CachingNotificationsRepository.realSourceKey,
    ownerStillCurrent: ownerStillCurrent(ref, ref.read(cacheOwnerProvider)),
    clock: ref.watch(marketCacheClockProvider),
  );
  ref.onDispose(caching.savedAt.dispose);
  return caching;
}

/// H5b: وقت النسخة المحفوظة المعروضة (`inbox:<lang>`) - null = حيّة
final notificationsSavedAtProvider = Provider.family<DateTime?, String>((ref, key) {
  final repo = ref.watch(notificationsRepositoryProvider);
  return watchSavedAt(ref, repo is CachingNotificationsRepository ? repo.savedAt : null, key);
});
