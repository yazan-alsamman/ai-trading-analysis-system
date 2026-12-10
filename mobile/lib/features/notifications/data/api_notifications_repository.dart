import '../../../core/data/json.dart';
import '../../../core/network/api_client.dart';
import '../../../core/network/api_exception.dart';
import '../models/app_notification.dart';
import 'notifications_repository.dart';

// ═══════════════════════════════════════════════════════════
// R6a: صندوق الإشعارات الحقيقي (docs/api/openapi.json + docs/notifications.md)
// ═══════════════════════════════════════════════════════════
//
//   GET    /me/notifications?limit=&offset=   (+ type، unread) → Page[NotificationRead]، الأحدث أول
//   GET    /me/notifications/unread-count     → {"count": N}
//   POST   /me/notifications/{id}/read        → 204 (404 مش إلك)
//   POST   /me/notifications/read-all         → 204
//   DELETE /me/notifications/{id}             → 204
// ما في restore ولا mark-unread ولا باراميتر لغة: العنوان والنص من الخادم بلغة
// تفضيلات الحساب، وبينعرضوا كما هم. الإشعارات بيعملها الخادم بس (ما منبعت
// إشعار من التطبيق، ولا `POST /me/notifications/test` أبدًا من الكود).
// ما في polling: التحميل عند فتح التطبيق والشاشة والسحب للتحديث.

class ApiNotificationsRepository implements NotificationsRepository {
  ApiNotificationsRepository(this._client, {this.pageSize = 50});

  final ApiClient _client;

  /// عناصر بكل صفحة (الخادم: 1–100، الافتراضي 30)
  final int pageSize;

  @override
  bool get supportsRestore => false;

  @override
  Future<List<AppNotification>> list({required String languageCode}) async =>
      (await page(languageCode: languageCode, offset: 0)).items;

  @override
  Future<NotificationsPage> page({required String languageCode, required int offset}) => _client.get(
        '/me/notifications',
        query: {'limit': pageSize, 'offset': offset < 0 ? 0 : offset},
        decode: (raw) => parseNotificationsPage(raw, requestedOffset: offset < 0 ? 0 : offset),
      );

  @override
  Future<int?> unreadCount() => _client.get(
        '/me/notifications/unread-count',
        decode: (raw) {
          final count = Json.from(raw)?.integer('count');
          if (count == null || count < 0) throw const FormatException('unread-count: no count');
          return count;
        },
      );

  /// الخادم ما عندو "غير مقروء": بس [read] = true بيبعت شي
  @override
  Future<void> setRead(String id, {required bool read}) async {
    if (!read) return;
    await _client.post<void>('/me/notifications/${Uri.encodeComponent(id)}/read', decode: (_) {});
  }

  @override
  Future<void> markAllRead() => _client.post<void>('/me/notifications/read-all', decode: (_) {});

  /// 404 = مش موجود أصلًا (انحذف من جهاز تاني / انتهت مدته): نفس النتيجة
  @override
  Future<void> delete(String id) async {
    try {
      await _client.delete<void>('/me/notifications/${Uri.encodeComponent(id)}', decode: (_) {});
    } on ApiException catch (e) {
      if (e.kind != ApiErrorKind.notFound) rethrow;
    }
  }

  /// ما في route: الحذف بيتأجّل (DeferredCommits)، فما في شي يرجع
  @override
  Future<void> restore(String id) async => throw UnsupportedError('The server has no restore route');

  /// الخادم بينشئ إشعار التنبيه لحاله
  @override
  Future<bool> addPriceAlert(PriceAlertNotice notice) async => false;
}

/// `Page[NotificationRead]` → صفحة. عنصر ما بينقرا بينرمى (والـ offset بيحسبه
/// كمان)؛ نوع ما منعرفه بيضل. جسم مش صفحة → [FormatException] (خطأ خادم).
NotificationsPage parseNotificationsPage(Object? raw, {required int requestedOffset}) {
  final json = Json.from(raw);
  final rawItems = json?.raw['items'];
  if (json == null || rawItems is! List) throw const FormatException('Not a page');
  final items = [
    for (final item in rawItems)
      if (Json.from(item) case final entry?)
        if (NotificationDto(entry).toDomain() case final n?) n,
  ];
  final offset = json.integer('offset') ?? requestedOffset;
  final next = offset + rawItems.length;
  final total = json.integer('total');
  return NotificationsPage(
    items: items,
    hasMore: rawItems.isNotEmpty && (total == null ? false : next < total),
    nextOffset: next,
  );
}
