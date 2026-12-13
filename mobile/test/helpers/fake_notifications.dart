// R6d: test fakes for the notifications feature (the app's simulated inbox,
// local preferences and simulated Telegram link were deleted from lib/).
// - FakeNotificationsRepository: the old seeded inbox (same ids, texts EN + AR).
// - FakeNotificationServer: GET/PUT /me/notification-preferences +
//   GET /me/notifications/channels in memory (records every write).
// - FakeTelegramLinkRepository: POST link codes / DELETE on the same server.
// Never the real network.

import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:trading_app/core/data/json.dart';
import 'package:trading_app/core/network/api_exception.dart';
import 'package:trading_app/features/notifications/data/notification_preferences_repository.dart';
import 'package:trading_app/features/notifications/data/notification_test_repository.dart';
import 'package:trading_app/features/notifications/data/notifications_repository.dart';
import 'package:trading_app/features/notifications/data/telegram_link_repository.dart';
import 'package:trading_app/features/notifications/models/app_notification.dart';
import 'package:trading_app/features/notifications/models/notification_preferences.dart';
import 'package:trading_app/features/notifications/models/telegram_link.dart';

// ── Inbox ───────────────────────────────────────────────────

/// The seeded inbox the tests used before R6d (6 rows, newest first), built in
/// the requested language like the server would send them.
class FakeNotificationsRepository implements NotificationsRepository {
  FakeNotificationsRepository({DateTime Function()? clock, this.latency = Duration.zero, this.unread})
      : _clock = clock ?? DateTime.now,
        _created = (clock ?? DateTime.now)().toUtc() {
    _rows = [
      for (final (i, seed) in _seeds.indexed)
        _Row(
          id: 'notif-${i + 1}',
          seed: seed,
          createdAt: _created.subtract(seed.age),
          readAt: seed.read ? _created.subtract(seed.age) : null,
        ),
    ];
  }

  final DateTime Function() _clock;
  final DateTime _created;
  final Duration latency;

  /// The server unread count (null = none: the bell counts the list)
  int? unread;
  late final List<_Row> _rows;

  /// Every DELETE that reached this "server"
  final List<String> deleted = [];

  static const _seeds = [
    _Seed('signal', 'XAU/USD', Duration(minutes: 12), read: false),
    _Seed('price_alert', 'XAU/USD', Duration(minutes: 47), read: false),
    _Seed('signal', 'XAU/USD', Duration(hours: 2, minutes: 10), read: false),
    _Seed('system', null, Duration(hours: 5), read: true),
    _Seed('price_alert', 'XAU/USD', Duration(days: 1, hours: 2), read: true),
    _Seed('system', null, Duration(days: 2), read: true),
  ];

  static (String, String) texts(String id, String languageCode) {
    final ar = languageCode == 'ar';
    return switch (id) {
      'notif-1' => ar
          ? ('XAU/USD · صعود على 1h', 'يرى النموذج احتمال 64% أن يُبلَغ الهدف قبل الوقف. هذا احتمال وليس وعدًا.')
          : ('XAU/USD · Long on 1h', 'The model sees a 64% chance the target is reached before the stop. A probability, not a promise.'),
      'notif-2' => ar
          ? ('XAU/USD ارتفع إلى مستواك', 'تجاوز السعر صعودًا المستوى الذي حددته. أُوقف هذا التنبيه الآن.')
          : ('XAU/USD rose to your level', 'Price crossed above the level you set. This alert is now off.'),
      'notif-3' => ar
          ? ('XAU/USD · هبوط على 4h', 'يرى النموذج احتمال 58% أن يُبلَغ الهدف قبل الوقف. هذا احتمال وليس وعدًا.')
          : ('XAU/USD · Short on 4h', 'The model sees a 58% chance the target is reached before the stop. A probability, not a promise.'),
      'notif-4' => ar
          ? ('صيانة الخدمة الليلة', 'قد تتأخر بعض التحديثات لبضع دقائق.')
          : ('Service maintenance tonight', 'Some updates may arrive a few minutes late.'),
      'notif-5' => ar
          ? ('XAU/USD انخفض إلى مستواك', 'تجاوز السعر هبوطًا المستوى الذي حددته. أُوقف هذا التنبيه الآن.')
          : ('XAU/USD fell to your level', 'Price crossed below the level you set. This alert is now off.'),
      _ => ar
          ? ('أهلًا بك في AI Trading Assistance', 'ابدأ بقائمة المتابعة في الرئيسية. التطبيق لا ينفّذ أي صفقة، وكل قرار يبقى لك.')
          : ('Welcome to AI Trading Assistance', 'Start with the watchlist on Home. The app never places trades; every decision stays with you.'),
    };
  }

  Map<String, Object?> _json(_Row row, String languageCode) {
    final (title, body) = texts(row.id, languageCode);
    return {
      'id': row.id,
      'type': row.seed.type,
      'title': title,
      'body': body,
      'data': {if (row.seed.symbol != null) 'symbol': row.seed.symbol},
      'severity': 'info',
      'created_at': row.createdAt.toIso8601String(),
      'read_at': row.readAt?.toIso8601String(),
    };
  }

  /// `GET /unread-count` calls
  int unreadCalls = 0;

  @override
  Future<int?> unreadCount() async {
    unreadCalls++;
    return unread;
  }

  @override
  Future<NotificationsPage> page({required String languageCode, required int offset}) async {
    final all = await list(languageCode: languageCode);
    final items = offset <= 0 ? all : all.skip(offset).toList();
    return NotificationsPage(items: items, hasMore: false, nextOffset: offset + items.length);
  }

  @override
  Future<List<AppNotification>> list({required String languageCode}) async {
    if (latency > Duration.zero) await Future<void>.delayed(latency);
    final visible = [for (final r in _rows) if (!r.deleted) r]..sort((a, b) => b.createdAt.compareTo(a.createdAt));
    return [
      for (final r in visible)
        if (NotificationDto(Json(_json(r, languageCode))).toDomain() case final n?) n,
    ];
  }

  _Row _row(String id) => _rows.firstWhere((r) => r.id == id, orElse: () => throw StateError('notification $id not found'));

  @override
  Future<void> setRead(String id, {required bool read}) async {
    final row = _row(id);
    row.readAt = read ? (row.readAt ?? _clock().toUtc()) : null;
  }

  @override
  Future<void> markAllRead() async {
    final now = _clock().toUtc();
    for (final r in _rows) {
      r.readAt ??= now;
    }
  }

  @override
  Future<void> delete(String id) async {
    deleted.add(id);
    _row(id).deleted = true;
  }
}

final class _Seed {
  const _Seed(this.type, this.symbol, this.age, {required this.read});

  final String type;
  final String? symbol;
  final Duration age;
  final bool read;
}

final class _Row {
  _Row({required this.id, required this.seed, required this.createdAt, this.readAt});

  final String id;
  final _Seed seed;
  final DateTime createdAt;
  DateTime? readAt;
  bool deleted = false;
}

/// A server `notification` frame / `NotificationRead` body
Map<String, Object?> notificationJson({
  required String id,
  String type = 'price_alert',
  String title = 'XAU/USD crossed 2400.00',
  String body = 'Price: 2400.50',
  DateTime? createdAt,
  bool read = false,
  Map<String, Object?> data = const {},
}) =>
    {
      'id': id,
      'type': type,
      'title': title,
      'body': body,
      'data': data,
      'severity': 'warning',
      'created_at': (createdAt ?? DateTime.utc(2026, 10, 21, 14, 6)).toIso8601String(),
      'read_at': read ? DateTime.utc(2026, 10, 21, 14, 7).toIso8601String() : null,
    };

// ── Preferences + channels ──────────────────────────────────

/// The server's default matrix (docs/notifications.md + backend DEFAULT_MATRIX)
Map<String, Map<String, bool>> defaultMatrix() => {
      'signal': {'telegram': true, 'email': false, 'push': true},
      'backtest_completed': {'telegram': false, 'email': false, 'push': true},
      'backtest_failed': {'telegram': false, 'email': false, 'push': true},
      'security': {'telegram': false, 'email': true, 'push': false},
      'system': {'telegram': true, 'email': false, 'push': true},
      'new_post': {'telegram': false, 'email': false, 'push': true},
      'comment_reply': {'telegram': false, 'email': false, 'push': true},
      'content_hidden': {'telegram': false, 'email': true, 'push': true},
      'price_alert': {'telegram': true, 'email': false, 'push': true},
      'chat_message': {'telegram': true, 'email': false, 'push': true},
      'subscription_started': {'telegram': false, 'email': true, 'push': true},
      'subscription_renewed': {'telegram': false, 'email': true, 'push': false},
      'subscription_payment_failed': {'telegram': true, 'email': true, 'push': true},
      'subscription_canceled': {'telegram': false, 'email': true, 'push': true},
      'new_subscriber': {'telegram': false, 'email': true, 'push': true},
      'ai_setup': {'telegram': true, 'email': false, 'push': true},
      'paper_trade': {'telegram': false, 'email': false, 'push': true},
    };

/// `PreferencesRead` with the defaults (+ [extra] fields)
Map<String, Object?> preferencesJson({
  String language = 'ar',
  Map<String, Map<String, bool>>? matrix,
  Object? quietHours,
  Map<String, Object?> extra = const {},
}) =>
    {
      'matrix': matrix ?? defaultMatrix(),
      'min_signal_strength': 0.0,
      'only_valid_plans': false,
      'quiet_hours': quietHours,
      'language': language,
      'max_per_hour': {'telegram': 30, 'email': 30, 'push': 30},
      'updated_at': '2026-12-11T10:00:00Z',
      ...extra,
    };

/// `ChannelsRead`
Map<String, Object?> channelsJson({
  bool emailOn = true,
  String? address = 'trader@example.com',
  bool telegramOn = true,
  bool linked = false,
  String? username,
  bool pushOn = false,
  int devices = 0,
}) =>
    {
      'in_app': {'enabled_on_server': true},
      'telegram': {
        'enabled_on_server': telegramOn,
        'linked': linked,
        'username': username,
        'mode': 'polling',
      },
      'email': {'enabled_on_server': emailOn, 'address': address},
      'push': {'enabled_on_server': pushOn, 'devices': devices},
    };

/// In-memory preferences + channels "server" (the PUT echoes the stored body)
class FakeNotificationServer implements NotificationPreferencesRepository {
  FakeNotificationServer({String language = 'en', Map<String, Object?>? preferences, Map<String, Object?>? channels})
      : prefs = preferences ?? preferencesJson(language: language),
        channelsBody = channels ?? channelsJson();

  Map<String, Object?> prefs;
  Map<String, Object?> channelsBody;

  int reads = 0;
  int channelReads = 0;

  /// Every PUT body, in order
  final List<Map<String, Object?>> writes = [];

  /// Fails the next GET / PUT / channels call
  Object? readError;
  Object? writeError;
  Object? channelsError;

  /// Holds every PUT until [releaseWrite] (one PUT in flight)
  Completer<void>? writeGate;
  int inFlight = 0;
  int maxInFlight = 0;

  void releaseWrite() {
    final gate = writeGate;
    writeGate = null;
    gate?.complete();
  }

  @override
  Future<NotificationPreferences> read() async {
    reads++;
    if (readError case final e?) {
      readError = null;
      throw e;
    }
    return NotificationPreferences.fromJson(prefs);
  }

  @override
  Future<NotificationPreferences> write(NotificationPreferences preferences) async {
    final body = preferences.toPutBody();
    writes.add(body);
    inFlight++;
    if (inFlight > maxInFlight) maxInFlight = inFlight;
    try {
      if (writeGate case final gate?) await gate.future;
      if (writeError case final e?) {
        writeError = null;
        throw e;
      }
      prefs = {...body, 'updated_at': '2026-12-11T10:00:01Z'};
      return NotificationPreferences.fromJson(prefs);
    } finally {
      inFlight--;
    }
  }

  @override
  Future<NotificationChannels> channels() async {
    channelReads++;
    if (channelsError case final e?) {
      channelsError = null;
      throw e;
    }
    return NotificationChannels.fromJson(channelsBody);
  }

  /// The bot linked the chat (the user tapped Start)
  void linkTelegram({String? username = 'trader_tg'}) {
    channelsBody = {
      ...channelsBody,
      'telegram': {'enabled_on_server': true, 'linked': true, 'username': username, 'mode': 'polling'},
    };
  }

  bool get telegramLinked => (channelsBody['telegram'] as Map)['linked'] == true;

  /// The matrix value the server has stored
  bool stored(String type, String channel) => ((prefs['matrix'] as Map)[type] as Map)[channel] == true;
}

/// `POST /me/notifications/telegram/link` + `DELETE` on [server]
class FakeTelegramLinkRepository implements TelegramLinkRepository {
  FakeTelegramLinkRepository(this.server, {DateTime Function()? clock, this.deepLinks = true, this.configured = true})
      : _clock = clock ?? DateTime.now;

  final FakeNotificationServer server;
  final DateTime Function() _clock;
  bool deepLinks;

  /// false = the server has no bot (409)
  bool configured;
  var requests = 0;
  var unlinks = 0;
  Object? requestError;
  Object? unlinkError;

  @override
  Future<TelegramLinkCode> requestCode() async {
    requests++;
    if (!configured) throw const TelegramUnavailableException();
    if (requestError case final e?) {
      requestError = null;
      throw e;
    }
    final code = testTelegramLinkCode(requests);
    return parseTelegramLinkCode({
      'code': code,
      'deep_link': deepLinks ? 'https://t.me/TriadTestBot?start=$code' : null,
      'bot_username': 'TriadTestBot',
      'expires_in': 600,
    }, now: _clock().toUtc());
  }

  @override
  Future<void> unlink() async {
    unlinks++;
    if (unlinkError case final e?) {
      unlinkError = null;
      throw e;
    }
    server.channelsBody = {
      ...server.channelsBody,
      'telegram': {'enabled_on_server': true, 'linked': false, 'username': null, 'mode': 'polling'},
    };
  }
}

/// Deterministic 16-character codes: TGK0000000000001, …
String testTelegramLinkCode(int request) => 'TGK${request.toString().padLeft(13, '0')}';

/// A 409 like the server answers without a bot
ApiException conflictError() => const ApiException(ApiErrorKind.conflict, statusCode: 409);

/// The overrides that put [server] (and its Telegram) behind the app
List<Override> notificationServerOverrides(FakeNotificationServer server, {FakeTelegramLinkRepository? telegram}) => [
      notificationPreferencesRepositoryProvider.overrideWithValue(server),
      telegramLinkRepositoryProvider.overrideWith(
        (ref) => telegram ?? FakeTelegramLinkRepository(server, clock: ref.watch(telegramClockProvider)),
      ),
      notificationTestRepositoryProvider.overrideWith((ref) => FakeNotificationTestRepository(server)),
    ];

/// R6e: `POST /me/notifications/test` in memory. [linked] follows [server]
/// (telegram not linked → 409 like the server); [reply] decides the delivery.
class FakeNotificationTestRepository implements NotificationTestRepository {
  FakeNotificationTestRepository([this.server]);

  final FakeNotificationServer? server;

  /// Every channel sent, in order
  final List<NotificationChannel> sent = [];
  NotificationTestDelivery reply = NotificationTestDelivery.queued;
  Object? failNext;

  @override
  Future<NotificationTestDelivery> send(NotificationChannel channel) async {
    sent.add(channel);
    if (failNext case final e?) {
      failNext = null;
      throw e;
    }
    if (channel == NotificationChannel.telegram && server != null && !server!.telegramLinked) {
      throw const NotificationTestNotLinkedException();
    }
    return reply;
  }
}
